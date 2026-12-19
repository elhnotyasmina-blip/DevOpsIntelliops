<?php

namespace App\Modules\Users\Services;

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

class UserActivationService
{
    public function __construct(
        private readonly AuditTrail $audit,
    ) {}

    public function activate(
        string $token,
        string $password,
        Request $request,
    ): bool {
        $tokenHash = hash('sha256', $token);

        return DB::transaction(function () use (
            $tokenHash,
            $password,
            $request,
        ): bool {
            $candidate = UserInvitation::query()
                ->where('token_hash', $tokenHash)
                ->first();

            if ($candidate === null) {
                return false;
            }

            $user = User::query()
                ->lockForUpdate()
                ->find($candidate->user_id);

            if (
                $user === null
                || ! $user->isPending()
                || $user->has_activated
            ) {
                return false;
            }

            $invitation = UserInvitation::query()
                ->where('user_id', $user->getKey())
                ->where('token_hash', $tokenHash)
                ->lockForUpdate()
                ->first();

            if (
                $invitation === null
                || $invitation->isExpired()
            ) {
                return false;
            }

            $user->password = $password;
            $user->status = UserStatus::Active;
            $user->has_activated = true;
            $user->activated_at = now();
            $user->email_verified_at = now();

            $user->setRememberToken(Str::random(60));

            $user->save();

            $invitation->delete();

            $this->audit->record(
                AuditRecord::user(
                    $user->getKey(),
                    AuditAction::UserActivated,
                    $request,
                    AuditSubject::User,
                    $user->getKey(),
                )
            );

            return true;
        });
    }
}
