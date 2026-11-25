<?php

namespace App\Modules\Notifications\Tests\Unit;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Models\NotificationRule;
use App\Shared\Enums\Severity;
use Tests\TestCase;

class NotificationRuleTest extends TestCase
{
    public function test_rule_matches_from_its_minimum_severity(): void
    {
        $rule = NotificationRule::factory()->make(['min_severity' => Severity::High]);

        $this->assertTrue($rule->matches(IncidentType::Backend, Severity::Critical));
        $this->assertTrue($rule->matches(IncidentType::Backend, Severity::High));
        $this->assertFalse($rule->matches(IncidentType::Backend, Severity::Medium));
    }

    public function test_rule_limited_to_one_incident_type(): void
    {
        $rule = NotificationRule::factory()->make([
            'incident_type' => IncidentType::Vulnerability,
            'min_severity' => Severity::Low,
        ]);

        $this->assertTrue($rule->matches(IncidentType::Vulnerability, Severity::Low));
        $this->assertFalse($rule->matches(IncidentType::Pipeline, Severity::Critical));
    }

    public function test_inactive_rule_never_matches(): void
    {
        $rule = NotificationRule::factory()->make(['is_active' => false, 'min_severity' => Severity::Low]);

        $this->assertFalse($rule->matches(IncidentType::Backend, Severity::Critical));
    }
}
