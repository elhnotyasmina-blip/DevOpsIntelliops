<?php

namespace App\Modules\Notifications\Database\Factories;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Modules\Notifications\Models\NotificationLog;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Factories\Factory;

/**
 * @extends Factory<NotificationLog>
 *
 * incident_id doit etre fourni par le test (l'incident appartient au module Incidents).
 */
class NotificationLogFactory extends Factory
{
    protected $model = NotificationLog::class;

    /**
     * @return array<string, mixed>
     */
    public function definition(): array
    {
        return [
            'incident_type' => IncidentType::Backend,
            'severity' => Severity::High,
            'approval_id' => null,
            'user_id' => null,
            'channel' => Channel::Email,
            'recipient' => fake()->safeEmail(),
            'subject' => 'INCIDENT CRITIQUE',
            'message' => fake()->paragraph(),
            'status' => NotificationStatus::Pending,
            'attempts' => 1,
            'error' => null,
            'sent_at' => null,
            'read_at' => null,
        ];
    }
}
