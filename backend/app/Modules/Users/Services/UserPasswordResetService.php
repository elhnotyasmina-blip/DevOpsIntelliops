<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Password;

class UserPasswordResetService
{
    public function __construct(
        private readonly AuditTrail $audit,
    ) {}

    /**
     * @return array{user: User, token: string}
     */
    public function requestReset(
        string $userId,
        User $admin,
        Request $request,
    ): array {
        return DB::transaction(function () use (
            $userId,
            $admin,
            $request,
        ): array {
            $users = User::query()
                ->whereIn('id', [$admin->getKey(), $userId])
                ->orderBy('id')
                ->lockForUpdate()
                ->get()
                ->keyBy('id');

            $actor = $users->get($admin->getKey());

            abort_unless(
                $actor instanceof User
                && $actor->isActive()
                && $actor->isAdmin(),
                403,
            );

            $user = $users->get((int) $userId);

            abort_unless($user instanceof User, 404);

            abort_unless(
                $user->isActive(),
                409,
                'Only active accounts can receive password reset links.',
            );

            $broker = Password::broker();

            abort_if(
                $broker->getRepository()
                    ->recentlyCreatedToken($user),
                429,
                'Please wait before requesting another password reset link.',
            );

            $token = $broker->createToken($user);

            $this->audit->record(
                AuditRecord::user(
                    $actor->getKey(),
                    AuditAction::UserPasswordResetRequested,
                    $request,
                    AuditSubject::User,
                    $user->getKey(),
                )
            );

            return [
                'user' => $user,
                'token' => $token,
            ];
        });
    }
}
