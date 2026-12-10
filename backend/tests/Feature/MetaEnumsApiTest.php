<?php

namespace Tests\Feature;

use App\Modules\Agents\Enums\LlmProvider;
use App\Modules\Agents\Enums\ServiceStatus;
use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Enums\Severity;
use App\Shared\Support\PublicEnums;
use BackedEnum;
use Illuminate\Foundation\Testing\RefreshDatabase;
use InvalidArgumentException;
use Tests\TestCase;

/**
 * Listes officielles des valeurs fixes, lues par le frontend pour ses formulaires :
 * exactement les valeurs des enums du backend, en MAJUSCULES.
 */
class MetaEnumsApiTest extends TestCase
{
    use RefreshDatabase;

    private const ENUMS = '/api/v1/meta/enums';

    public function test_a_guest_cannot_read_the_lists(): void
    {
        $this->getJson(self::ENUMS)->assertUnauthorized();
    }

    public function test_every_connected_user_reads_the_official_lists(): void
    {
        $values = fn (string $enum): array => array_map(fn (BackedEnum $case) => $case->value, $enum::cases());

        $this->actingAs(User::factory()->create(['role' => null]), 'web')
            ->getJson(self::ENUMS)
            ->assertOk()
            ->assertExactJson(['data' => [
                'channels' => $values(Channel::class),
                'incident_types' => $values(IncidentType::class),
                'llm_providers' => $values(LlmProvider::class),
                'roles' => $values(Role::class),
                'service_statuses' => $values(ServiceStatus::class),
                'severities' => $values(Severity::class),
                'source_types' => $values(SourceType::class),
            ]])
            ->assertJsonPath('data.roles.0', 'ADMIN');
    }

    public function test_two_modules_cannot_publish_different_lists_under_the_same_name(): void
    {
        $enums = new PublicEnums;
        $enums->register('roles', Role::class);
        $enums->register('roles', Role::class);

        $this->expectException(InvalidArgumentException::class);
        $enums->register('roles', Severity::class);
    }
}
