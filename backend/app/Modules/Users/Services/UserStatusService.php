<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

class UserStatusService
{
    public function __construct(
        private readonly AuditTrail $audit,
        private readonly UserInvitationService $invitations,
    ) {}

    public function deactivate(
        string $userId,
        User $admin,
        Request $request,
    ): User {
        return DB::transaction(function () use (
            $userId,
            $admin,
            $request,
        ): User {
            [$actor, $user] = $this->lockUsers(
                $userId,
                $admin,
            );

            abort_if(
                $actor->is($user),
                403,
                'Administrators cannot deactivate their own account.',
            );

            abort_unless(
                $user->isActive(),
                409,
                'Only active accounts can be deactivated.',
            );

            $user->status = UserStatus::Inactive;

            $user->setRememberToken(Str::random(60));

            $user->save();

            $this->invalidateAccess($user);

            $user->invitation()->delete();

            $this->audit->record(
                AuditRecord::user(
                    $actor->getKey(),
                    AuditAction::UserDeactivated,
                    $request,
                    AuditSubject::User,
                    $user->getKey(),
                    details: [
                        'previous_status' => UserStatus::Active->value,
                        'status' => UserStatus::Inactive->value,
                    ],
                )
            );

            return $user;
        });
    }

    /**
     * @return array{user: User, token: string|null}
     */
    public function reactivate(
        string $userId,
        User $admin,
        Request $request,
    ): array {
        return DB::transaction(function () use (
            $userId,
            $admin,
            $request,
        ): array {
            [$actor, $user] = $this->lockUsers(
                $userId,
                $admin,
            );

            abort_unless(
                $user->isInactive(),
                409,
                'Only inactive accounts can be reactivated.',
            );

            $token = null;

            $user->status = $user->has_activated
                ? UserStatus::Active
                : UserStatus::Pending;

            $user->setRememberToken(Str::random(60));

            $user->save();

            $this->invalidateAccess($user);

            if ($user->isPending()) {
                $token = $this->invitations
                    ->generateInvitation($user);
            } else {
                $user->invitation()->delete();
            }

            $this->audit->record(
                AuditRecord::user(
                    $actor->getKey(),
                    AuditAction::UserReactivated,
                    $request,
                    AuditSubject::User,
                    $user->getKey(),
                    details: [
                        'previous_status' => UserStatus::Inactive->value,
                        'status' => $user->status->value,
                        'has_activated' => $user->has_activated,
                    ],
                )
            );

            if ($token !== null) {
                $this->audit->record(
                    AuditRecord::user(
                        $actor->getKey(),
                        AuditAction::UserInvitationResent,
                        $request,
                        AuditSubject::User,
                        $user->getKey(),
                    )
                );
            }

            return [
                'user' => $user,
                'token' => $token,
            ];
        });
    }

    /**
     * @return array{0: User, 1: User}
     */
    private function lockUsers(
        string $userId,
        User $admin,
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

        return [$actor, $user];
    }

    private function invalidateAccess(User $user): void
    {
        DB::table('sessions')
            ->where('user_id', $user->getKey())
            ->delete();

        DB::table('password_reset_tokens')
            ->where('email', $user->email)
            ->delete();
    }
}
