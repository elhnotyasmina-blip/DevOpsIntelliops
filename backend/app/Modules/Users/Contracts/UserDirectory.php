<?php

namespace App\Modules\Users\Contracts;

use App\Modules\Users\Enums\Role;

/**
 * Annuaire des utilisateurs, pour les autres modules : afficher le nom d'un utilisateur
 * a partir de son identifiant (par exemple l'acteur d'une ligne du journal d'audit),
 * sans acceder au modele User (frontiere Deptrac).
 */
interface UserDirectory
{
    /**
     * Noms des utilisateurs demandes, par identifiant. Un identifiant inconnu
     * (utilisateur supprime) est absent du resultat.
     *
     * @param  list<int>  $ids
     * @return array<int, string>
     */
    public function namesByIds(array $ids): array;

    /**
     * Nom, email et role actuels des utilisateurs demandes, par identifiant.
     * Un identifiant inconnu (utilisateur supprime) est absent du resultat.
     *
     * @param  list<int>  $ids
     * @return array<int, UserProfile>
     */
    public function profilesByIds(array $ids): array;

    /**
     * Identifiants des utilisateurs dont le nom ou l'email contient $search (sans tenir
     * compte des majuscules) et, si $role est donne, qui ont ce role.
     *
     * @return list<int>
     */
    public function idsMatching(?string $search, ?Role $role): array;
}
