<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Http\Requests\ForgotPasswordRequest;
use App\Modules\Users\Http\Requests\LoginRequest;
use App\Modules\Users\Http\Requests\ResetPasswordRequest;
use App\Modules\Users\Http\Resources\AuthUserResource;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Auth\Events\PasswordReset;
use Illuminate\Auth\Events\PasswordResetLinkSent;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Facades\Password;
use Illuminate\Support\Str;
use Symfony\Component\Mailer\Exception\TransportExceptionInterface;
use Throwable;

/**
 * Chaque action est tracee dans le journal d'audit (AuditTrail) : pas d'action sans trace.
 * Jamais de mot de passe ni de jeton dans les details.
 */
class AuthController extends Controller
{
    public function __construct(private readonly AuditTrail $audit) {}

    public function login(LoginRequest $request): JsonResponse
    {
        abort_unless($request->hasSession(), 403, 'Session required.');

        $credentials = [
            ...$request->validated(),
            'status' => UserStatus::Active->value,
        ];

        if (! Auth::guard('web')->attempt($credentials)) {
            // L'email tape permet de voir qu'un compte est attaque ; jamais le mot de passe
            $this->audit->record(AuditRecord::user(null, AuditAction::UserLoginFailed, $request,
                details: ['email' => $credentials['email']]));

            return response()->json([
                'message' => 'Invalid credentials.',
            ], 401);
        }

        $userId = Auth::guard('web')->id();

        try {
            $user = DB::transaction(function () use ($userId, $request): ?User {
                $user = User::query()
                    ->lockForUpdate()
                    ->find($userId);

                // Le compte peut avoir ete desactive depuis la verification des identifiants
                if (
                    $user === null
                    || ! $user->isActive()
                    || $user->email !== $request->validated('email')
                    || ! Hash::check(
                        $request->validated('password'),
                        $user->password,
                    )
                ) {
                    $this->audit->record(AuditRecord::user(null, AuditAction::UserLoginFailed, $request,
                        details: ['email' => $request->validated('email')]));

                    return null;
                }

                $user->last_login_at = now();
                $user->save();

                $this->audit->record(AuditRecord::user($userId, AuditAction::UserLoginSucceeded, $request,
                    AuditSubject::User, $userId));

                return $user;
            });
        } catch (Throwable $exception) {
            // Pas de connexion sans trace : la session ouverte par attempt() est refermee
            Auth::guard('web')->logout();
            $request->session()->invalidate();
            $request->session()->regenerateToken();

            throw $exception;
        }

        if ($user === null) {
            Auth::guard('web')->logout();
            $request->session()->invalidate();
            $request->session()->regenerateToken();

            return response()->json([
                'message' => 'Invalid credentials.',
            ], 401);
        }

        Auth::guard('web')->setUser($user);

        $request->session()->regenerate(true);

        return response()->json([
            'message' => 'Login successful.',
            'user' => (new AuthUserResource($user))->resolve($request),
        ], 200);
    }

    public function logout(Request $request): JsonResponse
    {
        abort_unless($request->hasSession(), 403, 'Session required.');
        $userId = Auth::guard('web')->id();

        $this->audit->record(AuditRecord::user($userId, AuditAction::UserLogout, $request,
            AuditSubject::User, $userId));

        Auth::guard('web')->logout();

        $request->session()->invalidate();
        $request->session()->regenerateToken();

        return response()->json([
            'message' => 'Logout successful.',
        ], 200);
    }

    public function me(Request $request): JsonResponse
    {
        return response()->json([
            'user' => (new AuthUserResource($request->user()))->resolve($request),
        ], 200);
    }

    public function forgotPassword(ForgotPasswordRequest $request): JsonResponse
    {
        // Trace AVANT l'envoi (un email envoye ne s'annule pas). Trace aussi pour un email
        // inconnu, sans indiquer s'il existe : la reponse reste identique pour l'appelant.
        $this->audit->record(AuditRecord::user(null, AuditAction::PasswordResetRequested, $request,
            details: ['email' => $request->validated('email')]));

        $broker = Password::broker();

        $broker->getTimebox()->call(function () use ($request, $broker): void {
            $reset = DB::transaction(function () use ($request, $broker): ?array {
                $user = User::query()
                    ->where('email', $request->validated('email'))
                    ->lockForUpdate()
                    ->first();

                if ($user === null || ! $user->isActive()) {
                    return null;
                }

                if ($broker->getRepository()->recentlyCreatedToken($user)) {
                    return null;
                }

                return [
                    'user' => $user,
                    'token' => $broker->createToken($user),
                ];
            });

            if ($reset !== null) {
                try {
                    $reset['user']->sendPasswordResetNotification($reset['token']);
                    event(new PasswordResetLinkSent($reset['user']));
                } catch (TransportExceptionInterface $exception) {
                    report($exception);
                }
            }
        }, 200000);

        return response()->json([
            'message' => 'If the email exists, a password reset link will be sent.',
        ], 200);
    }

    public function resetPassword(ResetPasswordRequest $request): JsonResponse
    {
        $resetUser = null;

        // Verrou avant la validation du jeton pour serialiser les reinitialisations
        $status = DB::transaction(function () use ($request, &$resetUser): string {
            User::query()
                ->where('email', $request->validated('email'))
                ->lockForUpdate()
                ->first();

            return Password::reset(
                [
                    ...$request->validated(),
                    'status' => UserStatus::Active->value,
                ],
                function (User $user, string $password) use ($request, &$resetUser): void {
                    // Mot de passe change et trace dans la meme transaction : tout ou rien
                    $user->forceFill([
                        'password' => $password,
                    ])->setRememberToken(Str::random(60));

                    $user->save();

                    DB::table('sessions')
                        ->where('user_id', $user->getKey())
                        ->delete();

                    $this->audit->record(AuditRecord::user($user->getKey(), AuditAction::PasswordResetCompleted,
                        $request, AuditSubject::User, $user->getKey()));

                    $resetUser = $user;
                }
            );
        });

        if ($status !== Password::PASSWORD_RESET) {
            // Jeton invalide ou expire : plusieurs echecs peuvent signaler une attaque
            $this->audit->record(AuditRecord::user(null, AuditAction::PasswordResetFailed, $request,
                details: ['email' => $request->validated('email'), 'reason' => $status]));

            return response()->json([
                'message' => 'Invalid or expired password reset token.',
            ], 422);
        }

        if ($resetUser instanceof User) {
            if ($request->hasSession()
                && Auth::guard('web')->id() === $resetUser->getKey()) {
                Auth::guard('web')->logout();
                $request->session()->invalidate();
                $request->session()->regenerateToken();
            }

            event(new PasswordReset($resetUser));
        }

        return response()->json([
            'message' => 'Password reset successful.',
        ], 200);
    }
}
