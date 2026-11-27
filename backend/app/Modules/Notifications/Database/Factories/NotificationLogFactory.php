<?php

namespace App\Modules\Notifications\Database\Factories;

use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Modules\Notifications\Models\NotificationLog;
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
            'user_id' => null,
            'channel' => Channel::Email,
            'recipient' => fake()->safeEmail(),
            'subject' => 'INCIDENT CRITIQUE',
            'message' => fake()->paragraph(),
            'status' => NotificationStatus::Pending,
            'error' => null,
            'sent_at' => null,
        ];
    }
}
