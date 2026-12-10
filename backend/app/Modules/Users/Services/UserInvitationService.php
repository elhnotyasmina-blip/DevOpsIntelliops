<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Modules\Users\Models\UserInvitation;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

class UserInvitationService
{
    public function __construct(
        private readonly AuditTrail $audit,
    ) {}

    /**
     * @return array{user: User, token: string}
     */
    public function invite(
        string $name,
        string $email,
        Role $role,
        User $admin,
        Request $request,
    ): array {
        return DB::transaction(function () use (
            $name,
            $email,
            $role,
            $admin,
            $request,
        ): array {
            $admin = User::query()
                ->lockForUpdate()
                ->find($admin->getKey());

            abort_unless(
                $admin instanceof User
                && $admin->isActive()
                && $admin->isAdmin(),
                403,
            );

            $user = new User;

            $user->name = $name;
            $user->email = $email;
            $user->role = $role;
            $user->password = Str::random(64);
            $user->status = UserStatus::Pending;
            $user->has_activated = false;
            $user->activated_at = null;
            $user->email_verified_at = null;
            $user->created_by = $admin->getKey();

            $user->save();

            $token = $this->generateInvitation($user);

            $this->audit->record(
                AuditRecord::user(
                    $admin->getKey(),
                    AuditAction::UserCreated,
                    $request,
                    AuditSubject::User,
                    $user->getKey(),
                    details: [
                        'email' => $user->email,
                        'role' => $role->value,
                        'status' => UserStatus::Pending->value,
                    ],
                )
            );

            return [
                'user' => $user,
                'token' => $token,
            ];
        });
    }

    /**
     * @return array{user: User, token: string}
     */
    public function resend(
        string $userId,
        User $admin,
        Request $request,
    ): array {
        return DB::transaction(function () use (
            $userId,
            $admin,
            $request,
        ): array {
            [$admin, $user] = $this->lockUsers(
                $userId,
                $admin,
            );

            abort_unless(
                $user->isPending() && ! $user->has_activated,
                409,
                'Only pending invitations can be resent.',
            );

            $token = $this->generateInvitation($user);

            $this->audit->record(
                AuditRecord::user(
                    $admin->getKey(),
                    AuditAction::UserInvitationResent,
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

    public function cancel(
        string $userId,
        User $admin,
        Request $request,
    ): User {
        return DB::transaction(function () use (
            $userId,
            $admin,
            $request,
        ): User {
            [$admin, $user] = $this->lockUsers(
                $userId,
                $admin,
            );

            abort_unless(
                $user->isPending() && ! $user->has_activated,
                409,
                'Only pending invitations can be cancelled.',
            );

            $user->status = UserStatus::Inactive;
            $user->save();

            $user->invitation()->delete();

            $this->audit->record(
                AuditRecord::user(
                    $admin->getKey(),
                    AuditAction::UserInvitationCancelled,
                    $request,
                    AuditSubject::User,
                    $user->getKey(),
                    details: [
                        'previous_status' => UserStatus::Pending->value,
                        'status' => UserStatus::Inactive->value,
                    ],
                )
            );

            return $user;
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

    /**
     * Must be called inside a transaction with the user locked
     * or immediately after creating a new user.
     */
    public function generateInvitation(User $user): string
    {
        $user->invitation()->delete();

        $token = bin2hex(random_bytes(32));

        $invitation = new UserInvitation;

        $invitation->user_id = $user->getKey();
        $invitation->token_hash = hash('sha256', $token);
        $invitation->expires_at = now()->addHours(24);

        $invitation->save();

        return $token;
    }
}
