<?php

namespace App\Modules\Notifications\Database\Factories;

use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Models\NotificationRule;
use App\Shared\Enums\Severity;
use Illuminate\Database\Eloquent\Factories\Factory;

/**
 * @extends Factory<NotificationRule>
 */
class NotificationRuleFactory extends Factory
{
    protected $model = NotificationRule::class;

    /**
     * @return array<string, mixed>
     */
    public function definition(): array
    {
        return [
            'incident_type' => null,
            'min_severity' => Severity::High,
            'channel' => Channel::Email,
            'is_active' => true,
        ];
    }
}
