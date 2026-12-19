<?php

namespace App\Modules\Users\Contracts;

use App\Modules\Users\Enums\Role;

/**
 * Ce qu'un autre module peut afficher d'un utilisateur (par exemple l'acteur d'une ligne
 * du journal d'audit) : valeurs actuelles, pas celles du moment de l'action.
 */
final readonly class UserProfile
{
    public function __construct(
        public string $name,
        public string $email,
        public ?Role $role,
    ) {}
}
