<?php

namespace App\Modules\Users\Policies;

use App\Modules\Users\Contracts\HasRole;
use App\Modules\Users\Models\User;

/**
 * Gestion des utilisateurs et attribution des roles : administrateur uniquement.
 */
class UserPolicy
{
    public function viewAny(HasRole $user): bool
    {
        return $user->isAdmin();
    }

    /**
     * Chacun voit son propre profil ; l'administrateur voit tout le monde.
     */
    public function view(User $user, User $target): bool
    {
        return $user->isAdmin() || $user->is($target);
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
     * Changer le role d'un utilisateur. L'administrateur ne modifie pas son propre role :
     * il ne peut ni se retirer ses droits par erreur, ni s'en donner d'autres.
     */
    public function assignRole(User $user, User $target): bool
    {
        return $user->isAdmin() && ! $user->is($target);
    }

    public function delete(User $user, User $target): bool
    {
        return $user->isAdmin() && ! $user->is($target);
    }
}
