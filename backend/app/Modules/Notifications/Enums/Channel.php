<?php

namespace App\Modules\Notifications\Enums;

/**
 * Canaux de diffusion de l'agent 3.
 */
enum Channel: string
{
    case Dashboard = 'dashboard';
    case Email = 'email';
    case Teams = 'teams';
    case Slack = 'slack';
    case Sms = 'sms';
}
