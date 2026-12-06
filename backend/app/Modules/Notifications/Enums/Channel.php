<?php

namespace App\Modules\Notifications\Enums;

/**
 * Canaux de diffusion de l'agent 3 : seulement ceux qu'il sait reellement envoyer, pour que
 * l'administrateur ne puisse pas creer une regle qui echouerait a chaque envoi.
 * Un nouveau canal (Slack, SMS...) s'ajoute ici le jour ou l'agent 3 le prend en charge.
 */
enum Channel: string
{
    case Dashboard = 'DASHBOARD';
    case Email = 'EMAIL';
    case Teams = 'TEAMS';
}
