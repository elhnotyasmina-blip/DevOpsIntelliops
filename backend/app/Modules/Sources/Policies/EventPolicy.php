<?php

namespace App\Modules\Sources\Policies;

use App\Modules\Users\Contracts\HasRole;

/**
 * Liste brute des evenements, toutes sources confondues : espace administrateur.
 * Un membre du groupe IT voit les evenements a travers les incidents de son espace.
 * Les evenements sont crees par l'agent 1 (authentification machine), jamais par un utilisateur.
 */
class EventPolicy
{
    public function viewAny(HasRole $user): bool
    {
        return $user->isAdmin();
    }

    public function view(HasRole $user): bool
    {
        return $user->isAdmin();
    }
}
