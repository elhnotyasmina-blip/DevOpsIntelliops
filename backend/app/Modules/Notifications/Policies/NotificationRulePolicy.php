<?php

namespace App\Modules\Notifications\Policies;

use App\Modules\Users\Contracts\HasRole;

/**
 * Regles de notification : consultation par tout utilisateur avec un role,
 * gestion par l'administrateur.
 */
class NotificationRulePolicy
{
    public function viewAny(HasRole $user): bool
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

    public function delete(HasRole $user): bool
    {
        return $user->isAdmin();
    }
}
