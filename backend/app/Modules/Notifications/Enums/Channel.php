<?php

namespace App\Modules\Notifications\Enums;

/**
 * Canaux de diffusion de l'agent 3.
 */
enum Channel: string
{
    case Dashboard = 'DASHBOARD';
    case Email = 'EMAIL';
    case Teams = 'TEAMS';
    case Slack = 'SLACK';
    case Sms = 'SMS';
}
