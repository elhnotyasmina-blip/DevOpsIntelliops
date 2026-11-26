<?php

namespace App\Modules\Incidents\Policies;

use App\Modules\Incidents\Models\Approval;
use App\Modules\Users\Contracts\HasRole;

/**
 * Validation humaine des actions sensibles.
 */
class ApprovalPolicy
{
    public function viewAny(HasRole $user): bool
    {
        return $user->hasAnyRole();
    }

    public function view(HasRole $user): bool
    {
        return $user->hasAnyRole();
    }

    /**
     * Approuver ou refuser : uniquement le role responsable du type d'incident
     * (jamais l'administrateur), et une seule fois, tant que la demande est en attente.
     */
    public function decide(HasRole $user, Approval $approval): bool
    {
        return $approval->isPending()
            && $user->canApproveFor($approval->incident->type->responsibleRole());
    }
}
