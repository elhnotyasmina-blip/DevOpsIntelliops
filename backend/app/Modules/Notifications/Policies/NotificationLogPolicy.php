<?php

namespace App\Modules\Notifications\Policies;

use App\Modules\Users\Contracts\HasRole;

/**
 * Historique des notifications : consultation par tout utilisateur avec un role.
 * Il est ecrit par l'agent 3, jamais modifie par un utilisateur.
 */
class NotificationLogPolicy
{
    public function viewAny(HasRole $user): bool
    {
        return $user->hasAnyRole();
    }

    public function view(HasRole $user): bool
    {
        return $user->hasAnyRole();
    }
}
