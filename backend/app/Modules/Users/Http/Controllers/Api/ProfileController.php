<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Http\Requests\UpdatePasswordRequest;
use App\Modules\Users\Http\Requests\UpdateProfileRequest;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Hash;
use Illuminate\Support\Str;
use Illuminate\Validation\ValidationException;

/**
 * Parametres > Mon compte : chaque utilisateur connecte (meme sans role) modifie son
 * propre profil, et rien d'autre. Chaque modification est tracee dans la meme transaction.
 */
class ProfileController extends Controller
{
    public function __construct(private readonly AuditTrail $audit) {}

    public function update(UpdateProfileRequest $request): JsonResponse
    {
        $user = $this->user($request);
        $user = DB::transaction(function () use ($user, $request): User {
            $user = User::query()->lockForUpdate()->find($user->getKey());

            abort_unless($user instanceof User && $user->isActive(), 401);

            $before = $user->name;

            $user->name = $request->validated('name');
            $user->save();

            $this->audit->record(AuditRecord::user($user->id, AuditAction::ProfileUpdated, $request,
                AuditSubject::User, $user->id, [
                    'before' => ['name' => $before],
                    'after' => ['name' => $user->name],
                ]));

            return $user;
        });

        return response()->json(['user' => $user]);
    }

    /**
     * Le mot de passe actuel est obligatoire : une session volee ne suffit pas a prendre
     * le compte. Apres le changement, les autres sessions de l'utilisateur sont fermees.
     */
    public function updatePassword(UpdatePasswordRequest $request): JsonResponse
    {
        $user = $this->user($request);

        $currentSession = $request->hasSession() ? $request->session()->getId() : null;

        $updatedUser = DB::transaction(function () use ($user, $request, $currentSession): ?User {
            $user = User::query()->lockForUpdate()->find($user->getKey());

            abort_unless($user instanceof User && $user->isActive(), 401);

            if (! Hash::check($request->validated('current_password'), $user->password)) {
                // Plusieurs echecs peuvent signaler une session volee : trace, sans aucun mot de passe
                $this->audit->record(AuditRecord::user($user->id, AuditAction::PasswordChangeFailed, $request,
                    AuditSubject::User, $user->id, ['reason' => 'CURRENT_PASSWORD_INCORRECT']));

                return null;
            }

            $user->forceFill([
                'password' => $request->validated('password'),
            ])->setRememberToken(Str::random(60));

            $user->save();

            DB::table('password_reset_tokens')
                ->where('email', $user->email)
                ->delete();

            // Deconnexion des autres appareils ; la session en cours reste ouverte
            DB::table('sessions')
                ->where('user_id', $user->id)
                ->when($currentSession !== null, fn ($query) => $query->where('id', '!=', $currentSession))
                ->delete();

            $this->audit->record(AuditRecord::user($user->id, AuditAction::PasswordChanged, $request,
                AuditSubject::User, $user->id));

            return $user;
        });

        if ($updatedUser === null) {
            throw ValidationException::withMessages([
                'current_password' => ['The current password is incorrect.'],
            ]);
        }

        Auth::guard('web')->setUser($updatedUser);

        // Nouvel identifiant pour la session en cours (l'ancien ne vaut plus rien)
        if ($request->hasSession()) {
            $request->session()->regenerate(true);
        }

        return response()->json([
            'message' => 'Password changed.',
        ]);
    }

    private function user(Request $request): User
    {
        $user = $request->user();
        abort_unless($user instanceof User, 401);

        return $user;
    }
}
