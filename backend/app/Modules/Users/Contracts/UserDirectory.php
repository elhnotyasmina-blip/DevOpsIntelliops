<?php

namespace App\Modules\Users\Contracts;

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
}
