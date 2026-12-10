<?php

namespace Tests\Feature;

use App\Modules\Agents\Enums\LlmProvider;
use App\Modules\Agents\Models\AiSetting;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditSubject;
use Illuminate\Database\QueryException;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Client\Request;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

/**
 * Parametres > IA : lecture seule. Le backend demande leur configuration aux agents a chaque
 * affichage (aucune copie), et l'administrateur peut tester la connexion au LLM configure.
 */
class AiSettingsApiTest extends TestCase
{
    use RefreshDatabase;

    private const AI = '/api/v1/settings/ai';

    private const LLM_TEST = '/api/v1/settings/llm/test';

    private const PROVIDER = '/api/v1/settings/ai/llm-provider';

    private const STATUS_URL = 'http://agents-api:8080/status';

    private const LLM_URL = 'http://ollama:11434/api/version';

    protected function setUp(): void
    {
        parent::setUp();

        config([
            'services.agents.api_url' => 'http://agents-api:8080',
            'services.llm.base_url' => 'http://ollama:11434',
        ]);
        Http::preventStrayRequests();
    }

    /**
     * @return array<string, mixed>
     */
    private function report(array $overrides = []): array
    {
        return array_replace_recursive([
            'schema_version' => '1.0',
            'version' => '0.1.0',
            'llm' => ['provider' => 'ollama', 'model' => 'llama3.1:8b'],
            'available_providers' => ['OLLAMA'],
            'thresholds' => ['confidence' => 0.7, 'similarity' => null, 'dedup_window_minutes' => null],
        ], $overrides);
    }

    /**
     * Connecte cet utilisateur pour la requete suivante. Le garde Sanctum garde en memoire le
     * premier utilisateur d'un test (une seule application pour toutes les requetes du test) :
     * on l'oublie, comme en production ou chaque requete repart de zero.
     */
    private function actingAsUser(User $user): static
    {
        $this->app['auth']->forgetGuards();

        return $this->actingAs($user, 'web');
    }

    private function admin(): User
    {
        return User::factory()->role(Role::Admin)->create();
    }

    // ------------------------------------------------------------------ lecture

    public function test_a_guest_or_a_user_without_role_sees_nothing(): void
    {
        $this->getJson(self::AI)->assertUnauthorized();

        $this->actingAsUser(User::factory()->create(['role' => null]))
            ->getJson(self::AI)
            ->assertForbidden();

        Http::assertNothingSent();
    }

    public function test_every_role_reads_what_the_agents_report(): void
    {
        Http::fake([self::STATUS_URL => Http::response($this->report())]);

        foreach (Role::cases() as $role) {
            $this->actingAsUser(User::factory()->role($role)->create())
                ->getJson(self::AI)
                ->assertOk()
                ->assertJsonPath('data.agents.status', 'ONLINE')
                ->assertJsonPath('data.agents.version', '0.1.0')
                ->assertJsonPath('data.llm.selected_provider', 'OLLAMA')
                ->assertJsonPath('data.llm.provider', 'ollama')
                ->assertJsonPath('data.llm.available_providers', ['OLLAMA'])
                ->assertJsonPath('data.llm.model', 'llama3.1:8b')
                ->assertJsonPath('data.thresholds.confidence', 0.7)
                ->assertJsonPath('data.thresholds.similarity', null)
                ->assertJsonPath('data.thresholds.dedup_window_minutes', null)
                ->assertJsonPath('data.policies.approval_ttl_minutes', 30)
                ->assertJsonPath('data.policies.audit_secrets_masked', true);
        }
    }

    public function test_values_are_read_from_the_agents_each_time_never_copied(): void
    {
        Http::fakeSequence(self::STATUS_URL)
            ->push($this->report())
            ->push($this->report(['thresholds' => ['confidence' => 0.9, 'similarity' => 0.85, 'dedup_window_minutes' => 10]]));

        $admin = $this->admin();

        $this->actingAsUser($admin)->getJson(self::AI)->assertJsonPath('data.thresholds.confidence', 0.7);
        $this->actingAsUser($admin)->getJson(self::AI)
            ->assertJsonPath('data.thresholds.confidence', 0.9)
            ->assertJsonPath('data.thresholds.similarity', 0.85)
            ->assertJsonPath('data.thresholds.dedup_window_minutes', 10);
    }

    public function test_unreachable_agents_are_shown_offline(): void
    {
        Http::fake([self::STATUS_URL => fn () => throw new ConnectionException('timeout')]);

        $this->actingAsUser($this->admin())
            ->getJson(self::AI)
            ->assertOk()
            ->assertJsonPath('data.agents.status', 'OFFLINE')
            ->assertJsonPath('data.llm.model', null)
            ->assertJsonPath('data.thresholds.confidence', null)
            // Les politiques du backend restent affichees
            ->assertJsonPath('data.policies.approval_ttl_minutes', 30);
    }

    public function test_an_error_answer_is_shown_offline(): void
    {
        Http::fake([self::STATUS_URL => Http::response(['detail' => 'boom'], 500)]);

        $this->actingAsUser($this->admin())->getJson(self::AI)->assertJsonPath('data.agents.status', 'OFFLINE');
    }

    public function test_no_agents_address_configured_means_offline_without_any_call(): void
    {
        config(['services.agents.api_url' => null]);

        $this->actingAsUser($this->admin())->getJson(self::AI)->assertJsonPath('data.agents.status', 'OFFLINE');

        Http::assertNothingSent();
    }

    public function test_a_redirect_is_never_followed(): void
    {
        Http::fake([
            self::STATUS_URL => Http::response('', 302, ['Location' => 'http://169.254.169.254/latest/meta-data']),
            '*' => Http::response($this->report()),
        ]);

        $this->actingAsUser($this->admin())->getJson(self::AI)->assertJsonPath('data.agents.status', 'OFFLINE');

        Http::assertSentCount(1);
    }

    /**
     * @return array<string, array{0: array<string, mixed>}>
     */
    public static function invalidReports(): array
    {
        return [
            'autre version du contrat' => [['schema_version' => '2.0']],
            'seuil hors de 0..1' => [['thresholds' => ['confidence' => 1.5]]],
            'seuil en texte' => [['thresholds' => ['confidence' => 'haut']]],
            'fenetre trop longue' => [['thresholds' => ['dedup_window_minutes' => 100000]]],
            'modele avec du HTML' => [['llm' => ['model' => '<script>alert(1)</script>']]],
            'version trop longue' => [['version' => str_repeat('1', 51)]],
            'fournisseur inconnu' => [['available_providers' => ['MISTRAL']]],
        ];
    }

    /**
     * @param  array<string, mixed>  $overrides
     */
    #[DataProvider('invalidReports')]
    public function test_a_report_outside_the_contract_is_never_displayed(array $overrides): void
    {
        Http::fake([self::STATUS_URL => Http::response($this->report($overrides))]);

        $this->actingAsUser($this->admin())
            ->getJson(self::AI)
            ->assertOk()
            ->assertJsonPath('data.agents.status', 'INVALID')
            ->assertJsonPath('data.llm.model', null)
            ->assertJsonPath('data.thresholds.confidence', null);
    }

    public function test_a_missing_threshold_key_is_refused(): void
    {
        $report = $this->report();
        unset($report['thresholds']['similarity']);
        Http::fake([self::STATUS_URL => Http::response($report)]);

        $this->actingAsUser($this->admin())->getJson(self::AI)->assertJsonPath('data.agents.status', 'INVALID');
    }

    public function test_unknown_fields_from_the_agents_are_not_passed_on(): void
    {
        Http::fake([self::STATUS_URL => Http::response($this->report([
            'llm' => ['api_key' => 'sk-should-never-leave'],
            'internal' => ['database_url' => 'postgresql://x:y@db'],
        ]))]);

        $response = $this->actingAsUser($this->admin())->getJson(self::AI)->assertOk();

        $this->assertStringNotContainsString('sk-should-never-leave', $response->getContent());
        $this->assertStringNotContainsString('postgresql://', $response->getContent());
    }

    public function test_reading_is_not_audited_and_no_route_modifies_the_ai_settings(): void
    {
        Http::fake([self::STATUS_URL => Http::response($this->report())]);
        $admin = $this->admin();

        $this->actingAsUser($admin)->getJson(self::AI)->assertOk();
        $this->audit->assertNothingRecorded();

        foreach (['postJson', 'putJson', 'patchJson', 'deleteJson'] as $method) {
            $this->actingAsUser($admin)->{$method}(self::AI, ['thresholds' => ['confidence' => 0.1]])
                ->assertStatus(405);
        }
    }

    // ------------------------------------------------------------------ choix du fournisseur

    public function test_ollama_is_the_default_provider(): void
    {
        $this->assertSame(LlmProvider::Ollama, AiSetting::currentProvider());
    }

    public function test_only_the_admin_chooses_the_provider(): void
    {
        $this->putJson(self::PROVIDER, ['llm_provider' => 'OPENAI', 'current_password' => 'password'])->assertUnauthorized();

        foreach (Role::responsibles() as $role) {
            $this->actingAsUser(User::factory()->role($role)->create())
                ->putJson(self::PROVIDER, ['llm_provider' => 'OPENAI', 'current_password' => 'password'])
                ->assertForbidden();
        }

        $this->assertSame(LlmProvider::Ollama, AiSetting::currentProvider());
    }

    public function test_admin_switches_to_openai_when_the_agents_have_it_ready(): void
    {
        Http::fake([self::STATUS_URL => Http::response($this->report(['available_providers' => ['OLLAMA', 'OPENAI']]))]);
        $admin = $this->admin();

        $this->actingAsUser($admin)
            ->putJson(self::PROVIDER, ['llm_provider' => 'OPENAI', 'current_password' => 'password'])
            ->assertOk()
            ->assertJsonPath('data.llm_provider', 'OPENAI');

        $this->assertSame(LlmProvider::OpenAi, AiSetting::currentProvider());
        $this->assertDatabaseHas('ai_settings', ['id' => 1, 'llm_provider' => 'OPENAI', 'updated_by' => $admin->id]);

        $record = $this->audit->assertRecorded(AuditAction::LlmProviderChanged);
        $this->assertSame((string) $admin->id, $record->actorId);
        $this->assertSame(AuditSubject::AiSettings, $record->subjectType);
        $this->assertSame(['llm_provider' => 'OLLAMA'], $record->details['before']);
        $this->assertSame(['llm_provider' => 'OPENAI'], $record->details['after']);

        Http::fake([self::STATUS_URL => Http::response($this->report(['available_providers' => ['OLLAMA', 'OPENAI']]))]);
        $this->actingAsUser($admin)->getJson(self::AI)->assertJsonPath('data.llm.selected_provider', 'OPENAI');
    }

    public function test_a_wrong_password_changes_nothing_and_is_audited(): void
    {
        Http::fake([self::STATUS_URL => Http::response($this->report(['available_providers' => ['OLLAMA', 'OPENAI']]))]);

        $this->actingAsUser($this->admin())
            ->putJson(self::PROVIDER, ['llm_provider' => 'OPENAI', 'current_password' => 'not-my-password'])
            ->assertUnprocessable()
            ->assertJsonValidationErrors('current_password');

        $this->assertSame(LlmProvider::Ollama, AiSetting::currentProvider());
        $record = $this->audit->assertRecorded(AuditAction::LlmProviderChangeFailed);
        $this->assertSame('CURRENT_PASSWORD_INCORRECT', $record->details['reason']);
        $this->assertStringNotContainsString('not-my-password', json_encode($record->details, JSON_THROW_ON_ERROR));
        $this->audit->assertNotRecorded(AuditAction::LlmProviderChanged);
        // Mot de passe faux : les agents ne sont meme pas interroges
        Http::assertNothingSent();
    }

    public function test_openai_is_refused_when_the_agents_do_not_have_it_ready(): void
    {
        Http::fake([self::STATUS_URL => Http::response($this->report(['available_providers' => ['OLLAMA']]))]);

        $this->actingAsUser($this->admin())
            ->putJson(self::PROVIDER, ['llm_provider' => 'OPENAI', 'current_password' => 'password'])
            ->assertConflict();

        $this->assertSame(LlmProvider::Ollama, AiSetting::currentProvider());
        $this->assertSame('PROVIDER_NOT_AVAILABLE', $this->audit->assertRecorded(AuditAction::LlmProviderChangeFailed)->details['reason']);
    }

    public function test_openai_is_refused_when_the_agents_are_offline(): void
    {
        Http::fake([self::STATUS_URL => fn () => throw new ConnectionException('timeout')]);

        $this->actingAsUser($this->admin())
            ->putJson(self::PROVIDER, ['llm_provider' => 'OPENAI', 'current_password' => 'password'])
            ->assertConflict();

        $this->assertSame(LlmProvider::Ollama, AiSetting::currentProvider());
    }

    public function test_going_back_to_ollama_is_always_possible_even_with_the_agents_offline(): void
    {
        AiSetting::query()->whereKey(1)->update(['llm_provider' => 'OPENAI']);
        Http::fake([self::STATUS_URL => fn () => throw new ConnectionException('timeout')]);

        $this->actingAsUser($this->admin())
            ->putJson(self::PROVIDER, ['llm_provider' => 'OLLAMA', 'current_password' => 'password'])
            ->assertOk()
            ->assertJsonPath('data.llm_provider', 'OLLAMA');

        $this->assertSame(LlmProvider::Ollama, AiSetting::currentProvider());
        Http::assertNothingSent();
    }

    public function test_only_known_providers_are_accepted(): void
    {
        foreach (['MISTRAL', 'http://evil.example/v1', 'ollama', ''] as $value) {
            $this->actingAsUser($this->admin())
                ->putJson(self::PROVIDER, ['llm_provider' => $value, 'current_password' => 'password'])
                ->assertUnprocessable()
                ->assertJsonValidationErrors('llm_provider');
        }

        $this->actingAsUser($this->admin())
            ->putJson(self::PROVIDER, ['llm_provider' => 'OLLAMA'])
            ->assertJsonValidationErrors('current_password');
    }

    public function test_the_database_refuses_an_unknown_provider(): void
    {
        $this->expectException(QueryException::class);

        AiSetting::query()->whereKey(1)->update(['llm_provider' => 'MISTRAL']);
    }

    public function test_the_database_refuses_a_second_settings_row(): void
    {
        $this->expectException(QueryException::class);

        DB::table('ai_settings')->insert(['id' => 2, 'llm_provider' => 'OLLAMA']);
    }

    public function test_choosing_the_provider_is_rate_limited(): void
    {
        $admin = $this->admin();

        for ($i = 0; $i < 5; $i++) {
            $this->actingAsUser($admin)->putJson(self::PROVIDER, ['llm_provider' => 'OLLAMA', 'current_password' => 'wrong']);
        }

        $this->actingAsUser($admin)
            ->putJson(self::PROVIDER, ['llm_provider' => 'OLLAMA', 'current_password' => 'password'])
            ->assertTooManyRequests();
    }

    // ------------------------------------------------------------------ test du LLM

    public function test_only_the_admin_tests_the_llm(): void
    {
        $this->postJson(self::LLM_TEST)->assertUnauthorized();

        foreach (Role::responsibles() as $role) {
            $this->actingAsUser(User::factory()->role($role)->create())
                ->postJson(self::LLM_TEST)
                ->assertForbidden();
        }

        Http::assertNothingSent();
    }

    public function test_admin_sees_the_llm_online_with_its_latency_and_the_test_is_audited(): void
    {
        Http::fake([self::LLM_URL => Http::response(['version' => '0.5.0'])]);
        $admin = $this->admin();

        $this->actingAsUser($admin)
            ->postJson(self::LLM_TEST)
            ->assertOk()
            ->assertJsonPath('data.status', 'ONLINE')
            ->assertJsonStructure(['data' => ['status', 'latency_ms', 'checked_at']]);

        $record = $this->audit->assertRecorded(AuditAction::LlmConnectionTested);
        $this->assertSame((string) $admin->id, $record->actorId);
        $this->assertSame('ONLINE', $record->details['status']);
    }

    public function test_an_unreachable_llm_is_offline(): void
    {
        Http::fake([self::LLM_URL => fn () => throw new ConnectionException('refused')]);

        $this->actingAsUser($this->admin())
            ->postJson(self::LLM_TEST)
            ->assertOk()
            ->assertJsonPath('data.status', 'OFFLINE')
            ->assertJsonPath('data.latency_ms', null);

        $this->assertSame('OFFLINE', $this->audit->assertRecorded(AuditAction::LlmConnectionTested)->details['status']);
    }

    public function test_the_screen_cannot_choose_the_address_called(): void
    {
        Http::fake([self::LLM_URL => Http::response(['version' => '0.5.0'])]);

        $this->actingAsUser($this->admin())
            ->postJson(self::LLM_TEST, ['url' => 'http://169.254.169.254/latest/meta-data', 'base_url' => 'http://evil'])
            ->assertOk();

        Http::assertSentCount(1);
        Http::assertSent(fn (Request $request) => $request->url() === self::LLM_URL);
    }

    public function test_the_llm_test_is_rate_limited(): void
    {
        Http::fake([self::LLM_URL => Http::response(['version' => '0.5.0'])]);
        $admin = $this->admin();

        for ($i = 0; $i < 5; $i++) {
            $this->actingAsUser($admin)->postJson(self::LLM_TEST)->assertOk();
        }

        $this->actingAsUser($admin)->postJson(self::LLM_TEST)->assertTooManyRequests();
    }

    public function test_the_limit_is_per_user_another_admin_is_not_blocked(): void
    {
        Http::fake([self::LLM_URL => Http::response(['version' => '0.5.0'])]);

        for ($i = 0; $i < 6; $i++) {
            $this->actingAsUser($this->admin())->postJson(self::LLM_TEST)->assertOk();
        }
    }
}
