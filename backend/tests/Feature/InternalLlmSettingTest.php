<?php

namespace Tests\Feature;

use App\Modules\Agents\Models\AiSetting;
use App\Shared\Audit\AuditAction;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\InternalApiTestCase;

/**
 * Agent 2 : lit, avant chaque analyse, le fournisseur du LLM choisi par l'administrateur
 * (droit settings:read, conteneur backend-internal).
 */
class InternalLlmSettingTest extends InternalApiTestCase
{
    use RefreshDatabase;

    private const ROUTE = '/api/v1/internal/settings/llm';

    public function test_agent_2_reads_the_provider_chosen_by_the_admin(): void
    {
        $this->actingAsAgent(['settings:read'], 'intelliops-agent-analysis')
            ->getJson(self::ROUTE)
            ->assertOk()
            ->assertExactJson([
                'schema_version' => '1.0',
                'llm_provider' => 'OLLAMA',
                'updated_at' => AiSetting::current()?->updated_at?->utc()->toIso8601ZuluString(),
            ]);

        AiSetting::query()->whereKey(1)->update(['llm_provider' => 'OPENAI']);

        $this->actingAsAgent(['settings:read'], 'intelliops-agent-analysis')
            ->getJson(self::ROUTE)
            ->assertJsonPath('llm_provider', 'OPENAI');
    }

    public function test_never_an_address_nor_a_key(): void
    {
        $response = $this->actingAsAgent(['settings:read'], 'intelliops-agent-analysis')->getJson(self::ROUTE)->assertOk();

        $this->assertSame(['schema_version', 'llm_provider', 'updated_at'], array_keys($response->json()));
    }

    public function test_falls_back_to_ollama_if_the_row_is_missing(): void
    {
        AiSetting::query()->delete();

        $this->actingAsAgent(['settings:read'], 'intelliops-agent-analysis')
            ->getJson(self::ROUTE)
            ->assertOk()
            ->assertJsonPath('llm_provider', 'OLLAMA')
            ->assertJsonPath('updated_at', null);
    }

    public function test_an_agent_without_the_right_is_refused_and_audited(): void
    {
        $this->actingAsAgent(['events:write'])->getJson(self::ROUTE)->assertForbidden();

        $this->assertSame('settings:read', $this->audit->assertRecorded(AuditAction::AgentScopeDenied)->details['required_scope']);
    }

    public function test_an_unknown_caller_is_refused(): void
    {
        $this->getJson(self::ROUTE)->assertUnauthorized();
    }

    public function test_agents_cannot_change_the_provider(): void
    {
        foreach (['postJson', 'putJson', 'patchJson', 'deleteJson'] as $method) {
            $this->actingAsAgent(['settings:read'])->{$method}(self::ROUTE, ['llm_provider' => 'OPENAI'])->assertStatus(405);
        }
    }
}
