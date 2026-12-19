<?php

namespace App\Modules\Users\Contracts;

use App\Modules\Users\Enums\Role;

/**
 * Ce que les autres modules ont le droit de savoir d'un utilisateur pour les autorisations.
 * Les policies des modules recoivent ce contrat, jamais le modele User (frontiere Deptrac).
 */
interface HasRole
{
    public function getId(): int;

    public function getRole(): ?Role;

    /**
     * L'utilisateur a-t-il un role ? Sans role : aucun droit (moindre privilege).
     */
    public function hasAnyRole(): bool;

    public function isAdmin(): bool;

    /**
     * Peut-il approuver une action sensible dont le role responsable est donne ?
     */
    public function canApproveFor(Role $responsible): bool;
}
