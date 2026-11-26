<?php

namespace App\Modules\Incidents\Policies;

use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Contracts\HasRole;

/**
 * Incidents : tout utilisateur avec un role les voit (pas de travail en silo) ;
 * seuls l'administrateur et le role responsable du type en changent le statut.
 */
class IncidentPolicy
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
     * Changer le statut (pris en charge, resolu, clos).
     */
    public function update(HasRole $user, Incident $incident): bool
    {
        return $user->isAdmin()
            || $user->getRole() === $incident->type->responsibleRole();
    }
}
