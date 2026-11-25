<?php

namespace App\Modules\Users\Http\Controllers\Api;

use App\Modules\Users\Http\Requests\ForgotPasswordRequest;
use App\Modules\Users\Http\Requests\LoginRequest;
use App\Modules\Users\Http\Requests\ResetPasswordRequest;
use App\Modules\Users\Models\User;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Auth\Events\PasswordReset;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Auth;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Password;
use Illuminate\Support\Str;

class AuthController extends Controller
{
    public function login(LoginRequest $request): JsonResponse
    {
        abort_unless($request->hasSession(), 403, 'Session required.');
        $credentials = $request->validated();

        if (! Auth::guard('web')->attempt($credentials)) {
            return response()->json([
                'message' => 'Invalid credentials.',
            ], 401);
        }

        $request->session()->regenerate();

        return response()->json([
            'message' => 'Login successful.',
            'user' => Auth::guard('web')->user(),
        ], 200);
    }

    public function logout(Request $request): JsonResponse
    {
        abort_unless($request->hasSession(), 403, 'Session required.');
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
            'user' => $request->user(),
        ], 200);
    }

    public function forgotPassword(ForgotPasswordRequest $request): JsonResponse
    {
        Password::sendResetLink($request->validated());

        return response()->json([
            'message' => 'If the email exists, a password reset link will be sent.',
        ], 200);
    }

    public function resetPassword(ResetPasswordRequest $request): JsonResponse
    {
        $status = Password::reset(
            $request->validated(),
            function (User $user, string $password) use ($request): void {
                DB::transaction(function () use ($user, $password): void {
                    $user->forceFill([
                        'password' => $password,
                    ])->setRememberToken(Str::random(60));

                    $user->save();

                    DB::table('sessions')
                        ->where('user_id', $user->getKey())
                        ->delete();
                });

                if ($request->hasSession()
                    && Auth::guard('web')->id() === $user->getKey()) {
                    Auth::guard('web')->logout();
                    $request->session()->invalidate();
                    $request->session()->regenerateToken();
                }

                event(new PasswordReset($user));
            }
        );

        if ($status !== Password::PASSWORD_RESET) {
            return response()->json([
                'message' => 'Invalid or expired password reset token.',
            ], 422);
        }

        return response()->json([
            'message' => 'Password reset successful.',
        ], 200);
    }
}
