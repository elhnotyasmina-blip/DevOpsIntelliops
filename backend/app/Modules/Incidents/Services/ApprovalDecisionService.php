<?php

namespace App\Modules\Incidents\Services;

use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Contracts\ActiveUserLock;
use App\Modules\Users\Contracts\HasRole;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Gate;

class ApprovalDecisionService
{
    public function __construct(
        private readonly ApprovalExpiration $expiration,
        private readonly AuditTrail $audit,
        private readonly ActiveUserLock $users,
    ) {}

    public function decide(
        int $approvalId,
        HasRole $user,
        ApprovalStatus $decision,
        ?string $comment,
        Request $request,
    ): Approval {
        abort_unless(
            in_array($decision, [
                ApprovalStatus::Approved,
                ApprovalStatus::Rejected,
            ], true),
            422,
            'Invalid approval decision.'
        );

        return DB::transaction(function () use (
            $approvalId,
            $user,
            $decision,
            $comment,
            $request
        ): Approval {
            $actor = $this->users->lockActive($user->getId());

            abort_if($actor === null, 401, 'Unauthenticated.');

            abort_unless($actor->hasAnyRole(), 403);

            $candidate = Approval::query()
                ->select(['id', 'incident_id'])
                ->findOrFail($approvalId);

            $incident = Incident::query()
                ->lockForUpdate()
                ->findOrFail($candidate->incident_id);

            $approval = Approval::query()
                ->where('incident_id', $incident->id)
                ->lockForUpdate()
                ->findOrFail($approvalId);

            $approval->setRelation('incident', $incident);

            Gate::forUser($actor)->authorize('view', $approval);

            abort_unless(
                $actor->canApproveFor($incident->type->responsibleRole()),
                403
            );

            abort_unless(
                $approval->isPending(),
                409,
                'This approval has already been decided.'
            );

            Gate::forUser($actor)->authorize('decide', $approval);

            $decidedAt = now();

            abort_if(
                $decidedAt->greaterThanOrEqualTo(
                    $this->expiration->expiresAt($approval)
                ),
                409,
                'This approval has expired.'
            );

            $approval->status = $decision;
            $approval->decided_by = $actor->getId();
            $approval->decided_at = $decidedAt;
            $approval->comment = $comment;
            $approval->save();

            $this->audit->record(AuditRecord::user(
                $actor->getId(),
                AuditAction::ApprovalDecided,
                $request,
                AuditSubject::Approval,
                $approval->id,
                [
                    'incident_id' => $approval->incident_id,
                    'previous_status' => ApprovalStatus::Pending->value,
                    'new_status' => $decision->value,
                ]
            ));

            return $approval;
        });
    }
}
