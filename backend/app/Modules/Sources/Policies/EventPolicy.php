<?php

namespace App\Modules\Sources\Policies;

use App\Modules\Users\Contracts\HasRole;

/**
 * Evenements : consultation par tout utilisateur avec un role.
 * Ils sont crees par l'agent 1 (authentification machine), jamais par un utilisateur.
 */
class EventPolicy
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
