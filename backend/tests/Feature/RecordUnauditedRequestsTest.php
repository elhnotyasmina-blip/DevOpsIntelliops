<?php

namespace Tests\Feature;

use App\Modules\Users\Models\User;
use App\Shared\Audit\ActorType;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditTrail;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Facades\Route;
use Tests\TestCase;

/**
 * Filet de securite du journal d'audit (middleware RecordUnauditedRequests, groupe "api") :
 * une modification sans ligne d'audit propre est tracee en HTTP_REQUEST.
 */
class RecordUnauditedRequestsTest extends TestCase
{
    use RefreshDatabase;

    protected function setUp(): void
    {
        parent::setUp();

        // Routes de test, comme une route de module (groupe "api", utilisateur connecte)
        Route::middleware(['api', 'auth:sanctum'])->prefix('api/v1/test')->group(function (): void {
            Route::post('forgotten', fn () => response()->json(['ok' => true]))->name('test.forgotten');
            Route::delete('forgotten/{id}', fn () => response()->noContent())->name('test.forgotten.delete');
            Route::get('read', fn () => response()->json(['ok' => true]));
            Route::post('refused', fn () => abort(422, 'Invalid.'));
            Route::post('audited', function () {
                app(AuditTrail::class)->record(AuditRecord::system(AuditAction::UserLogout));

                return response()->json(['ok' => true]);
            });
        });
    }

    public function test_a_modification_without_its_own_audit_line_is_recorded(): void
    {
        $user = User::factory()->create();

        $this->actingAs($user, 'web')
            ->postJson('/api/v1/test/forgotten', ['password' => 'Secret123!', 'note' => 'contenu'])
            ->assertOk();

        $record = $this->audit->assertRecorded(AuditAction::HttpRequest);
        $this->assertSame(ActorType::User, $record->actorType);
        $this->assertSame((string) $user->id, $record->actorId);
        // Seulement la route et le resultat : jamais le contenu envoye
        $this->assertSame([
            'method' => 'POST',
            'path' => '/api/v1/test/forgotten',
            'route' => 'test.forgotten',
            'status' => 200,
        ], $record->details);
    }

    public function test_every_modifying_method_is_covered(): void
    {
        $user = User::factory()->create();

        $this->actingAs($user, 'web')->deleteJson('/api/v1/test/forgotten/7')->assertNoContent();

        $this->audit->assertRecorded(AuditAction::HttpRequest,
            fn (AuditRecord $record): bool => $record->details['method'] === 'DELETE'
                && $record->details['path'] === '/api/v1/test/forgotten/7'
                && $record->details['status'] === 204);
    }

    public function test_a_refused_modification_is_recorded_with_its_status(): void
    {
        $this->actingAs(User::factory()->create(), 'web')->postJson('/api/v1/test/refused')->assertUnprocessable();

        $this->audit->assertRecorded(AuditAction::HttpRequest,
            fn (AuditRecord $record): bool => $record->details['status'] === 422);
    }

    public function test_a_route_that_writes_its_own_line_is_not_recorded_twice(): void
    {
        $this->actingAs(User::factory()->create(), 'web')->postJson('/api/v1/test/audited')->assertOk();

        $this->audit->assertRecorded(AuditAction::UserLogout);
        $this->audit->assertNotRecorded(AuditAction::HttpRequest);
    }

    public function test_a_reading_is_not_recorded(): void
    {
        $this->actingAs(User::factory()->create(), 'web')->getJson('/api/v1/test/read')->assertOk();

        $this->audit->assertNothingRecorded();
    }

    public function test_an_anonymous_call_is_not_recorded(): void
    {
        // N'importe qui peut en envoyer des milliers : refuse (401) sans remplir le journal
        $this->postJson('/api/v1/test/forgotten')->assertUnauthorized();

        $this->audit->assertNothingRecorded();
    }

    public function test_each_request_starts_without_any_line(): void
    {
        $user = User::factory()->create();

        // 1re requete : ecrit sa propre ligne. 2e : rien -> le filet doit agir pour elle
        $this->actingAs($user, 'web')->postJson('/api/v1/test/audited')->assertOk();
        $this->actingAs($user, 'web')->postJson('/api/v1/test/forgotten')->assertOk();

        $this->audit->assertRecorded(AuditAction::HttpRequest);
    }
}
