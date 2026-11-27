<?php

namespace App\Modules\Notifications\Database\Seeders;

use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Models\NotificationRule;
use App\Shared\Enums\Severity;
use Illuminate\Database\Seeder;

/**
 * Routage par defaut, pour tous les types d'incident :
 * tout sur le tableau de bord, email des HIGH, Teams des CRITICAL.
 */
class NotificationRulesSeeder extends Seeder
{
    public function run(): void
    {
        $rules = [
            [Channel::Dashboard, Severity::Low],
            [Channel::Email, Severity::High],
            [Channel::Teams, Severity::Critical],
        ];

        foreach ($rules as [$channel, $minSeverity]) {
            NotificationRule::updateOrCreate(
                ['incident_type' => null, 'channel' => $channel],
                ['min_severity' => $minSeverity, 'is_active' => true],
            );
        }
    }
}
