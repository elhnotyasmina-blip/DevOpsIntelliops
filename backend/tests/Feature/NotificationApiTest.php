<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Enums\Severity;
use Database\Seeders\DemoNotificationsSeeder;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Support\Str;
use PHPUnit\Framework\Attributes\DataProvider;
use Tests\TestCase;

class NotificationApiTest extends TestCase
{
    use RefreshDatabase;

    private const URL = '/api/v1/notifications';

    private function user(?Role $role, UserStatus $status = UserStatus::Active): User
    {
        return User::factory()->create(['role' => $role, 'status' => $status]);
    }

    /**
     * Sanctum garde le premier utilisateur en memoire : on l'oublie pour en changer dans un meme test.
     */
    private function signIn(User $user): static
    {
        $this->app->make('auth')->forgetGuards();

        return $this->actingAs($user, 'web');
    }

    private function notification(?User $recipient, array $attributes = []): NotificationLog
    {
        return NotificationLog::factory()->create([
            'user_id' => $recipient?->id,
            'incident_id' => $attributes['incident_id'] ?? Incident::factory()->create()->id,
            ...$attributes,
        ]);
    }

    /**
     * Une alerte envoyee a la meme personne par dashboard (reussi) et email (echec).
     *
     * @return array{NotificationLog, NotificationLog}
     */
    private function multiChannelAlert(?User $recipient, ?string $alertId = null): array
    {
        $alertId ??= (string) Str::uuid();

        return [
            $this->notification($recipient, [
                'alert_id' => $alertId, 'channel' => Channel::Dashboard, 'status' => NotificationStatus::Sent,
            ]),
            $this->notification($recipient, [
                'alert_id' => $alertId, 'channel' => Channel::Email, 'status' => NotificationStatus::Failed,
                'attempts' => 3, 'error' => 'SMTP timeout',
            ]),
        ];
    }

    /**
     * @return array<string, array{string, string}>
     */
    public static function routes(): array
    {
        return [
            'list' => ['GET', ''],
            'unread count' => ['GET', '/unread-count'],
            'detail' => ['GET', '/{id}'],
            'mark as read' => ['POST', '/{id}/read'],
            'mark all as read' => ['POST', '/read-all'],
        ];
    }

    #[DataProvider('routes')]
    public function test_guests_inactive_accounts_and_accounts_without_role_are_refused(string $method, string $path): void
    {
        $withoutRole = $this->user(null);
        $log = $this->notification($withoutRole);
        $url = self::URL.str_replace('{id}', (string) $log->id, $path);

        $this->json($method, $url)->assertUnauthorized();

        $this->signIn($withoutRole)->json($method, $url)->assertForbidden();

        $inactive = $this->user(Role::Backend, UserStatus::Inactive);
        $status = $this->signIn($inactive)->json($method, $url)->status();
        $this->assertContains($status, [401, 403]);

        $this->assertNull($log->refresh()->read_at);
    }

    public function test_it_member_sees_only_their_own_notifications(): void
    {
        $user = $this->user(Role::Backend);
        $mine = $this->notification($user);
        $this->notification($this->user(Role::Backend));
        $this->notification(null);

        $this->signIn($user)->getJson(self::URL)
            ->assertOk()
            ->assertJsonPath('meta.total', 1)
            ->assertJsonPath('data.0.id', $mine->id)
            ->assertJsonPath('data.0.can_mark_read', true);
    }

    public function test_admin_sees_every_notification_but_cannot_mark_them(): void
    {
        $this->notification($this->user(Role::Backend));
        $this->notification(null);

        $this->signIn($this->user(Role::Admin))->getJson(self::URL)
            ->assertOk()
            ->assertJsonPath('meta.total', 2)
            ->assertJsonPath('data.0.can_mark_read', false)
            ->assertJsonPath('data.1.can_mark_read', false);
    }

    public function test_one_alert_on_several_channels_is_one_line(): void
    {
        $user = $this->user(Role::Backend);
        [$first] = $this->multiChannelAlert($user);

        $this->signIn($user)->getJson(self::URL)
            ->assertOk()
            ->assertJsonPath('meta.total', 1)
            ->assertJsonPath('data.0.id', $first->id)
            ->assertJsonPath('data.0.deliveries.0.channel', 'DASHBOARD')
            ->assertJsonPath('data.0.deliveries.1.channel', 'EMAIL')
            ->assertJsonPath('data.0.deliveries.1.status', 'FAILED')
            ->assertJsonCount(2, 'data.0.deliveries');

        $this->getJson(self::URL.'/unread-count')->assertJsonPath('data.unread_count', 1);
    }

    public function test_the_same_alert_to_two_people_stays_two_lines_without_leaking(): void
    {
        $alertId = (string) Str::uuid();
        $user = $this->user(Role::Backend);
        $colleague = $this->user(Role::Backend);
        // Le collegue d'abord : sa ligne a le plus petit id de l'alerte
        $this->multiChannelAlert($colleague, $alertId);
        [$mine] = $this->multiChannelAlert($user, $alertId);

        $this->signIn($user)->getJson(self::URL)
            ->assertJsonPath('meta.total', 1)
            ->assertJsonPath('data.0.id', $mine->id)
            ->assertJsonCount(2, 'data.0.deliveries');
        $this->getJson(self::URL.'/'.$mine->id)->assertJsonCount(2, 'data.deliveries');

        $this->signIn($this->user(Role::Admin))->getJson(self::URL)
            ->assertJsonPath('meta.total', 2)
            ->assertJsonCount(2, 'data.0.deliveries')
            ->assertJsonCount(2, 'data.1.deliveries');
    }

    public function test_sends_without_a_user_are_grouped_for_the_admin(): void
    {
        [$first, $second] = $this->multiChannelAlert(null);

        $this->signIn($this->user(Role::Admin))->getJson(self::URL)
            ->assertJsonPath('meta.total', 1)
            ->assertJsonCount(2, 'data.0.deliveries');

        // Le detail demande par le second envoi montre la meme notification
        $this->getJson(self::URL.'/'.$second->id)
            ->assertJsonPath('data.id', $first->id)
            ->assertJsonCount(2, 'data.deliveries');
    }

    public function test_technical_details_are_for_the_admin_only(): void
    {
        $user = $this->user(Role::Backend);
        [$log] = $this->multiChannelAlert($user);

        $this->signIn($user)->getJson(self::URL.'/'.$log->id)
            ->assertOk()
            ->assertJsonMissingPath('data.deliveries.1.error')
            ->assertJsonMissingPath('data.deliveries.1.recipient')
            ->assertJsonMissingPath('data.deliveries.1.attempts');

        $this->signIn($this->user(Role::Admin))->getJson(self::URL.'/'.$log->id)
            ->assertOk()
            ->assertJsonPath('data.user_id', $user->id)
            ->assertJsonPath('data.deliveries.1.error', 'SMTP timeout')
            ->assertJsonPath('data.deliveries.1.attempts', 3);
    }

    public function test_detail_is_refused_to_another_member_and_404_when_unknown(): void
    {
        $log = $this->notification($this->user(Role::Backend));

        $this->signIn($this->user(Role::Backend));
        $this->getJson(self::URL.'/'.$log->id)->assertForbidden();
        $this->getJson(self::URL.'/999999')->assertNotFound();
        $this->getJson(self::URL.'/0')->assertNotFound();
        $this->getJson(self::URL.'/99999999999999999999999')->assertNotFound();
        $this->getJson(self::URL.'/abc')->assertNotFound();
    }

    public function test_severity_and_type_are_those_of_the_sending(): void
    {
        $user = $this->user(Role::Backend);
        $incident = Incident::factory()->type(IncidentType::Backend)->create(['severity' => Severity::Critical]);
        $this->notification($user, ['incident_id' => $incident->id, 'severity' => Severity::Critical]);

        $incident->update(['severity' => Severity::Low]);

        $this->signIn($user)->getJson(self::URL)
            ->assertJsonPath('data.0.severity', 'CRITICAL')
            ->assertJsonPath('data.0.incident_type', 'BACKEND');
    }

    public function test_filters(): void
    {
        $user = $this->user(Role::Backend);
        $approval = Approval::factory()->create();
        $critical = $this->notification($user, [
            'severity' => Severity::Critical, 'subject' => 'Memoire 100% pleine',
            'channel' => Channel::Teams, 'status' => NotificationStatus::Sent,
        ]);
        $withApproval = $this->notification($user, [
            'approval_id' => $approval->id, 'read_at' => now(), 'incident_type' => IncidentType::Ai,
            'subject' => 'Validation', 'channel' => Channel::Teams, 'status' => NotificationStatus::Sent,
        ]);
        [$multi] = $this->multiChannelAlert($user);
        $multi->update(['subject' => 'Autre']);

        $this->signIn($user);

        $expectations = [
            'severity=CRITICAL' => [$critical->id],
            'incident_type=AI' => [$withApproval->id],
            'unread=1' => [$multi->id, $critical->id],
            'unread=0' => [$withApproval->id],
            'has_approval=1' => [$withApproval->id],
            'has_approval=0' => [$multi->id, $critical->id],
            // Trouve par son second envoi
            'channel=EMAIL' => [$multi->id],
            'channel=EMAIL&status=FAILED' => [$multi->id],
            // Le meme envoi doit correspondre aux deux : l'email a echoue, le dashboard a reussi
            'channel=EMAIL&status=SENT' => [],
            'search=memoire' => [$critical->id],
            // % est un caractere, pas un joker
            'search=100%25' => [$critical->id],
        ];

        foreach ($expectations as $query => $ids) {
            $response = $this->getJson(self::URL.'?'.$query)->assertOk();
            $this->assertSame($ids, $response->json('data.*.id'), $query);
        }
    }

    public function test_list_is_paginated_newest_first(): void
    {
        $user = $this->user(Role::Backend);
        $old = $this->notification($user, ['created_at' => now()->subDay()]);
        foreach (range(1, 10) as $ignored) {
            $this->notification($user);
        }

        $this->signIn($user)->getJson(self::URL.'?per_page=10&page=2')
            ->assertOk()
            ->assertJsonPath('meta.total', 11)
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $old->id);
    }

    public function test_invalid_filters_are_refused(): void
    {
        $this->signIn($this->user(Role::Backend));

        foreach (['severity=critical', 'channel=SLACK', 'status=RETRYING', 'incident_type=X', 'unread=maybe', 'per_page=7', 'page=0', 'search='] as $query) {
            $this->getJson(self::URL.'?'.$query)->assertUnprocessable();
        }
    }

    public function test_recipient_marks_the_whole_alert_as_read_once(): void
    {
        $user = $this->user(Role::Backend);
        $alertId = (string) Str::uuid();
        [$first, $second] = $this->multiChannelAlert($user, $alertId);
        [$colleagueLog] = $this->multiChannelAlert($this->user(Role::Backend), $alertId);

        $this->signIn($user)->postJson(self::URL.'/'.$second->id.'/read')
            ->assertOk()
            ->assertJsonPath('data.id', $first->id)
            ->assertJsonPath('data.can_mark_read', false);

        $readAt = $first->refresh()->read_at;
        $this->assertNotNull($readAt);
        $this->assertNotNull($second->refresh()->read_at);
        $this->assertNull($colleagueLog->refresh()->read_at);

        // Deuxieme clic : accepte, premiere date conservee
        $this->travel(5)->minutes();
        $this->postJson(self::URL.'/'.$first->id.'/read')->assertOk();
        $this->assertTrue($readAt->equalTo($first->refresh()->read_at));
    }

    public function test_admin_and_other_members_cannot_mark_as_read(): void
    {
        $log = $this->notification($this->user(Role::Backend));

        foreach ([Role::Admin, Role::Backend] as $role) {
            $this->signIn($this->user($role))
                ->postJson(self::URL.'/'.$log->id.'/read')->assertForbidden();
        }

        $this->assertNull($log->refresh()->read_at);
    }

    public function test_mark_all_as_read_touches_only_own_notifications(): void
    {
        $user = $this->user(Role::Backend);
        $mine = $this->notification($user);
        $other = $this->notification($this->user(Role::Backend));
        $nobody = $this->notification(null);

        // L'administrateur voit tout, mais n'est destinataire de rien
        $this->signIn($this->user(Role::Admin));
        $this->getJson(self::URL.'/unread-count')->assertJsonPath('data.unread_count', 0);
        $this->postJson(self::URL.'/read-all')->assertOk();
        $this->assertNull($mine->refresh()->read_at);

        $this->signIn($user)->postJson(self::URL.'/read-all')
            ->assertOk()
            ->assertExactJson(['data' => ['unread_count' => 0]]);

        $this->assertNotNull($mine->refresh()->read_at);
        $this->assertNull($other->refresh()->read_at);
        $this->assertNull($nobody->refresh()->read_at);
    }

    public function test_reading_is_not_audited(): void
    {
        $user = $this->user(Role::Backend);
        $log = $this->notification($user);

        $this->signIn($user);
        $this->postJson(self::URL.'/'.$log->id.'/read')->assertOk();
        $this->postJson(self::URL.'/read-all')->assertOk();

        $this->audit->assertNotRecorded(AuditAction::HttpRequest);
    }

    public function test_a_refused_reading_is_audited(): void
    {
        $log = $this->notification($this->user(Role::Backend));

        $this->signIn($this->user(Role::Admin))
            ->postJson(self::URL.'/'.$log->id.'/read')->assertForbidden();

        $this->audit->assertRecorded(AuditAction::HttpRequest,
            fn (AuditRecord $record): bool => $record->details['route'] === 'notifications.read'
                && $record->details['status'] === 403);
    }

    public function test_demo_seeder_can_be_run_twice(): void
    {
        $this->user(Role::Security)->update(['email' => 'security@intelliops.local']);
        $backend = $this->user(Role::Backend);
        $backend->update(['email' => 'backend@intelliops.local']);

        $this->seed(DemoNotificationsSeeder::class);
        $this->seed(DemoNotificationsSeeder::class);

        $this->assertDatabaseCount('notification_logs', 6);
        $this->signIn($backend)->getJson(self::URL)->assertJsonPath('meta.total', 2);
    }

    public function test_demo_seeder_is_refused_in_production(): void
    {
        $this->app->detectEnvironment(fn (): string => 'production');

        $this->expectException(\RuntimeException::class);

        (new DemoNotificationsSeeder)->run();
    }
}
