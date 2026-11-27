<?php

namespace App\Modules\Sources\Policies;

use App\Modules\Users\Contracts\HasRole;

/**
 * Sources supervisees : tout utilisateur avec un role les consulte,
 * seul l'administrateur les gere.
 */
class SourcePolicy
{
    public function viewAny(HasRole $user): bool
    {
        return $user->hasAnyRole();
    }

    public function view(HasRole $user): bool
    {
        return $user->hasAnyRole();
    }

    public function create(HasRole $user): bool
    {
        return $user->isAdmin();
    }

    public function update(HasRole $user): bool
    {
        return $user->isAdmin();
    }

    /**
     * Une source avec des evenements n'est pas supprimee mais desactivee (historique).
     */
    public function delete(HasRole $user): bool
    {
        return $user->isAdmin();
    }
}
