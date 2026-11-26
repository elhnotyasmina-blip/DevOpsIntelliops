<?php

namespace App\Modules\Incidents\Policies;

use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Contracts\HasRole;

/**
 * Incidents : l'administrateur voit tout ; chaque membre du groupe IT ne voit que
 * les incidents de son espace (le type dont son role est responsable).
 * Les listes sont filtrees par Incident::visibleTo($user).
 */
class IncidentPolicy
{
    /**
     * Acceder a la liste (son contenu est ensuite filtre par visibleTo).
     */
    public function viewAny(HasRole $user): bool
    {
        return $user->hasAnyRole();
    }

    public function view(HasRole $user, Incident $incident): bool
    {
        return $incident->isVisibleTo($user);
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
