<?php

namespace App\Modules\Users\Services;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Str;

class UserUpdateService
{
    public function __construct(
        private readonly AuditTrail $audit,
        private readonly UserInvitationService $invitations,
    ) {}

    /**
     * @param  array<string, mixed>  $data
     * @return array{user: User, token: string|null}
     */
    public function update(
        string $userId,
        array $data,
        User $admin,
        Request $request,
    ): array {
        return DB::transaction(function () use (
            $userId,
            $data,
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

            $changes = [];
            $token = null;
            $roleChanged = false;
            $previousRole = $user->role;

            if (
                isset($data['name'])
                && $data['name'] !== $user->name
            ) {
                $changes['name'] = [
                    'previous' => $user->name,
                    'current' => $data['name'],
                ];

                $user->name = $data['name'];
            }

            if (
                isset($data['email'])
                && $data['email'] !== $user->email
            ) {
                abort_if(
                    $user->has_activated,
                    409,
                    'Email changes require a secure verification flow for activated accounts.',
                );

                $changes['email'] = [
                    'previous' => $user->email,
                    'current' => $data['email'],
                ];

                $user->email = $data['email'];
                $user->email_verified_at = null;
            }

            if (isset($data['role'])) {
                $newRole = Role::from($data['role']);

                if ($newRole !== $user->role) {
                    abort_unless(
                        $actor->can('assignRole', $user),
                        403,
                        'Administrators cannot change their own role.',
                    );

                    $user->role = $newRole;
                    $roleChanged = true;

                    $user->setRememberToken(Str::random(60));
                }
            }

            if ($changes === [] && ! $roleChanged) {
                return [
                    'user' => $user,
                    'token' => null,
                ];
            }

            $user->save();

            if (isset($changes['email'])) {
                DB::table('password_reset_tokens')
                    ->whereIn('email', [
                        $changes['email']['previous'],
                        $changes['email']['current'],
                    ])
                    ->delete();

                if ($user->isPending()) {
                    $token = $this->invitations
                        ->generateInvitation($user);
                } else {
                    $user->invitation()->delete();
                }
            }

            if ($roleChanged) {
                DB::table('sessions')
                    ->where('user_id', $user->getKey())
                    ->delete();

                $this->audit->record(
                    AuditRecord::user(
                        $actor->getKey(),
                        AuditAction::UserRoleChanged,
                        $request,
                        AuditSubject::User,
                        $user->getKey(),
                        details: [
                            'previous_role' => $previousRole?->value,
                            'role' => $user->role?->value,
                        ],
                    )
                );
            }

            if ($changes !== []) {
                $this->audit->record(
                    AuditRecord::user(
                        $actor->getKey(),
                        AuditAction::UserUpdated,
                        $request,
                        AuditSubject::User,
                        $user->getKey(),
                        details: [
                            'changes' => $changes,
                        ],
                    )
                );
            }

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
}
