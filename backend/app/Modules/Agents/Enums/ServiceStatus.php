<?php

namespace App\Modules\Agents\Enums;

/**
 * Etat d'un service IA vu par le backend (Parametres > IA).
 */
enum ServiceStatus: string
{
    // Il a repondu, avec un contenu conforme
    case Online = 'ONLINE';

    // Pas de reponse, erreur ou delai depasse
    case Offline = 'OFFLINE';

    // Il a repondu, mais pas au format convenu (docs/contrat-echange.md, etat des agents)
    case Invalid = 'INVALID';
}
