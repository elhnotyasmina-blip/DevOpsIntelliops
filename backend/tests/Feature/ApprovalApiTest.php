<?php

namespace Tests\Feature;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Enums\UserStatus;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Enums\Severity;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class ApprovalApiTest extends TestCase
{
    use RefreshDatabase;

    private const URL = '/api/v1/approvals';

    private function user(?Role $role): User
    {
        return User::factory()->create([
            'role' => $role,
            'status' => UserStatus::Active,
        ]);
    }

    private function approval(
        IncidentType $type = IncidentType::Vulnerability,
        array $attributes = [],
    ): Approval {
        $incident = Incident::factory()->create([
            'type' => $type,
        ]);

        return Approval::factory()->create(array_merge([
            'incident_id' => $incident->id,
            'status' => ApprovalStatus::Pending,
            'created_at' => now(),
        ], $attributes));
    }

    private function decisionUrl(Approval $approval): string
    {
        return self::URL.'/'.$approval->id.'/decide';
    }

    public function test_guest_cannot_access_approvals(): void
    {
        $approval = $this->approval();

        $this->getJson(self::URL)->assertUnauthorized();

        $this->getJson(self::URL.'/'.$approval->id)
            ->assertUnauthorized();

        $this->postJson($this->decisionUrl($approval), [
            'decision' => 'APPROVED',
        ])->assertUnauthorized();
    }

    public function test_inactive_user_cannot_access_approvals(): void
    {
        $user = User::factory()->create([
            'role' => Role::Security,
            'status' => UserStatus::Inactive,
        ]);

        $approval = $this->approval();

        $this->actingAs($user)
            ->getJson(self::URL)
            ->assertUnauthorized();

        $this->actingAs($user)
            ->getJson(self::URL.'/'.$approval->id)
            ->assertUnauthorized();

        $this->actingAs($user)
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
            ])->assertUnauthorized();
    }

    public function test_user_without_role_is_forbidden(): void
    {
        $approval = $this->approval();

        $this->actingAs($this->user(null))
            ->getJson(self::URL)
            ->assertForbidden();

        $this->getJson(self::URL.'/'.$approval->id)
            ->assertForbidden();

        $this->postJson($this->decisionUrl($approval), [
            'decision' => 'APPROVED',
        ])->assertForbidden();
    }

    public function test_admin_can_list_all_approvals(): void
    {
        $this->approval();
        $this->approval(IncidentType::Pipeline);

        $this->actingAs($this->user(Role::Admin))
            ->getJson(self::URL)
            ->assertOk()
            ->assertJsonCount(2, 'data')
            ->assertJsonPath('meta.total', 2)
            ->assertJsonPath('data.0.can_decide', false)
            ->assertJsonPath('data.1.can_decide', false);
    }

    public function test_each_it_role_only_sees_its_own_domain(): void
    {
        $approvals = [];

        foreach (IncidentType::cases() as $type) {
            $approvals[$type->value] = $this->approval($type);
        }

        foreach (IncidentType::cases() as $type) {
            $approval = $approvals[$type->value];

            $this->actingAs($this->user($type->responsibleRole()))
                ->getJson(self::URL)
                ->assertOk()
                ->assertJsonCount(1, 'data')
                ->assertJsonPath('data.0.id', $approval->id)
                ->assertJsonPath('data.0.can_decide', true);

            $this->getJson(self::URL.'/'.$approval->id)
                ->assertOk();

            foreach ($approvals as $other) {
                if ($other->id !== $approval->id) {
                    $this->getJson(self::URL.'/'.$other->id)
                        ->assertForbidden();
                }
            }
        }
    }

    public function test_empty_list_has_valid_pagination(): void
    {
        $this->actingAs($this->user(Role::Admin))
            ->getJson(self::URL)
            ->assertOk()
            ->assertJsonCount(0, 'data')
            ->assertJsonPath('meta.total', 0);
    }

    public function test_list_supports_pagination(): void
    {
        Approval::factory()->count(12)->create();

        $this->actingAs($this->user(Role::Admin))
            ->getJson(self::URL.'?per_page=10&page=2')
            ->assertOk()
            ->assertJsonCount(2, 'data')
            ->assertJsonPath('meta.total', 12)
            ->assertJsonPath('meta.current_page', 2)
            ->assertJsonPath('meta.per_page', 10);
    }

    public function test_list_supports_combined_filters(): void
    {
        $expected = $this->approval(attributes: [
            'action' => 'Restart PostgreSQL',
            'risk' => Severity::High,
        ]);

        $this->approval(attributes: [
            'action' => 'Restart PostgreSQL',
            'risk' => Severity::Low,
        ]);

        $this->approval(IncidentType::Pipeline, [
            'action' => 'Restart PostgreSQL',
            'risk' => Severity::High,
        ]);

        $this->approval(attributes: [
            'action' => 'Restart PostgreSQL',
            'risk' => Severity::High,
            'status' => ApprovalStatus::Rejected,
        ]);

        $this->actingAs($this->user(Role::Admin))
            ->getJson(self::URL.'?'.http_build_query([
                'search' => 'postgresql',
                'status' => 'PENDING',
                'risk' => 'HIGH',
                'incident_type' => IncidentType::Vulnerability->value,
            ]))
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $expected->id);
    }

    public function test_search_treats_wildcards_as_literal_characters(): void
    {
        $expected = $this->approval(attributes: [
            'action' => 'Restart service_100%',
        ]);

        $this->approval(attributes: [
            'action' => 'Restart serviceX1000',
        ]);

        $this->actingAs($this->user(Role::Admin))
            ->getJson(self::URL.'?'.http_build_query([
                'search' => 'service_100%',
            ]))
            ->assertOk()
            ->assertJsonCount(1, 'data')
            ->assertJsonPath('data.0.id', $expected->id);
    }

    public function test_list_sorts_risk_by_severity(): void
    {
        $low = $this->approval(attributes: [
            'risk' => Severity::Low,
        ]);

        $critical = $this->approval(attributes: [
            'risk' => Severity::Critical,
        ]);

        $high = $this->approval(attributes: [
            'risk' => Severity::High,
        ]);

        $this->actingAs($this->user(Role::Admin))
            ->getJson(self::URL.'?sort_by=risk&sort_direction=desc')
            ->assertOk()
            ->assertJsonPath('data.0.id', $critical->id)
            ->assertJsonPath('data.1.id', $high->id)
            ->assertJsonPath('data.2.id', $low->id);
    }

    public function test_list_sorts_by_creation_date(): void
    {
        $older = $this->approval(attributes: [
            'created_at' => now()->subMinutes(10),
        ]);

        $newer = $this->approval();

        $this->actingAs($this->user(Role::Admin))
            ->getJson(self::URL.'?sort_by=created_at&sort_direction=asc')
            ->assertOk()
            ->assertJsonPath('data.0.id', $older->id)
            ->assertJsonPath('data.1.id', $newer->id);
    }

    public function test_list_does_not_expose_evidence_or_comment(): void
    {
        $approval = $this->approval(attributes: [
            'evidence' => 'Sensitive evidence',
            'comment' => 'Private comment',
        ]);

        $this->actingAs($this->user(Role::Security))
            ->getJson(self::URL)
            ->assertOk()
            ->assertJsonMissingPath('data.0.evidence')
            ->assertJsonMissingPath('data.0.comment');

        $this->getJson(self::URL.'/'.$approval->id)
            ->assertOk()
            ->assertJsonPath('data.evidence', 'Sensitive evidence')
            ->assertJsonPath('data.comment', 'Private comment');
    }

    public function test_invalid_or_missing_approval_ids_return_not_found(): void
    {
        $this->actingAs($this->user(Role::Admin));

        foreach (['0', '-1', 'abc', '999999999999999999999999'] as $id) {
            $this->getJson(self::URL.'/'.$id)
                ->assertNotFound();

            $this->postJson(self::URL.'/'.$id.'/decide', [
                'decision' => 'APPROVED',
            ])->assertNotFound();
        }

        $this->getJson(self::URL.'/2147483647')
            ->assertNotFound();
    }

    public function test_invalid_list_parameters_are_rejected(): void
    {
        $this->actingAs($this->user(Role::Admin));

        foreach ([
            'status' => 'INVALID',
            'risk' => 'INVALID',
            'incident_type' => 'INVALID',
            'sort_by' => 'invalid_column',
            'sort_direction' => 'invalid',
            'page' => 0,
            'per_page' => 1000,
            'search' => str_repeat('a', 256),
        ] as $field => $value) {
            $this->getJson(self::URL.'?'.http_build_query([
                $field => $value,
            ]))
                ->assertUnprocessable()
                ->assertJsonValidationErrors($field);
        }
    }

    public function test_responsible_user_can_approve_and_audit_is_recorded(): void
    {
        $user = $this->user(Role::Security);
        $approval = $this->approval();

        $this->actingAs($user)
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
                'comment' => 'Verified and approved.',
            ])
            ->assertOk()
            ->assertJsonPath('data.status', 'APPROVED')
            ->assertJsonPath('data.decided_by', $user->id)
            ->assertJsonPath('data.comment', 'Verified and approved.')
            ->assertJsonPath('data.can_decide', false);

        $approval->refresh();

        $this->assertSame(ApprovalStatus::Approved, $approval->status);
        $this->assertSame($user->id, $approval->decided_by);
        $this->assertNotNull($approval->decided_at);

        $this->audit->assertRecorded(
            AuditAction::ApprovalDecided,
            fn (AuditRecord $record): bool => $record->actorId === (string) $user->id
        );
    }

    public function test_responsible_user_can_reject_without_comment(): void
    {
        $user = $this->user(Role::Security);
        $approval = $this->approval();

        $this->actingAs($user)
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'REJECTED',
            ])
            ->assertOk()
            ->assertJsonPath('data.status', 'REJECTED')
            ->assertJsonPath('data.comment', null);

        $this->assertSame(
            ApprovalStatus::Rejected,
            $approval->refresh()->status
        );

        $this->audit->assertRecorded(AuditAction::ApprovalDecided);
    }

    public function test_admin_cannot_decide(): void
    {
        $approval = $this->approval();

        $this->actingAs($this->user(Role::Admin))
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
            ])
            ->assertForbidden();

        $this->assertSame(
            ApprovalStatus::Pending,
            $approval->refresh()->status
        );

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_other_domain_cannot_decide(): void
    {
        $approval = $this->approval();

        $this->actingAs($this->user(Role::Devops))
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
            ])
            ->assertForbidden();

        $this->assertSame(
            ApprovalStatus::Pending,
            $approval->refresh()->status
        );

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_decision_cannot_be_changed(): void
    {
        $approval = $this->approval();

        $this->actingAs($this->user(Role::Security))
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
            ])->assertOk();

        $this->postJson($this->decisionUrl($approval), [
            'decision' => 'REJECTED',
        ])->assertConflict();

        $this->assertSame(
            ApprovalStatus::Approved,
            $approval->refresh()->status
        );

        $this->audit->assertRecorded(AuditAction::ApprovalDecided);
    }

    public function test_approval_can_be_decided_before_expiration(): void
    {
        $this->freezeTime();

        config(['incidents.approval_ttl_minutes' => 30]);

        $approval = $this->approval(attributes: [
            'created_at' => now()->subMinutes(30)->addSecond(),
        ]);

        $this->actingAs($this->user(Role::Security))
            ->getJson(self::URL.'/'.$approval->id)
            ->assertOk()
            ->assertJsonPath('data.is_expired', false)
            ->assertJsonPath('data.can_decide', true);

        $this->postJson($this->decisionUrl($approval), [
            'decision' => 'APPROVED',
        ])->assertOk();
    }

    public function test_approval_expires_at_exact_deadline(): void
    {
        $this->freezeTime();

        config(['incidents.approval_ttl_minutes' => 30]);

        $approval = $this->approval(attributes: [
            'created_at' => now()->subMinutes(30),
        ]);

        $this->actingAs($this->user(Role::Security))
            ->getJson(self::URL.'/'.$approval->id)
            ->assertOk()
            ->assertJsonPath('data.is_expired', true)
            ->assertJsonPath('data.can_decide', false);

        $this->postJson($this->decisionUrl($approval), [
            'decision' => 'APPROVED',
        ])->assertConflict();

        $this->assertSame(
            ApprovalStatus::Pending,
            $approval->refresh()->status
        );

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_expired_approval_cannot_be_rejected(): void
    {
        $this->freezeTime();

        config(['incidents.approval_ttl_minutes' => 30]);

        $approval = $this->approval(attributes: [
            'created_at' => now()->subMinutes(31),
        ]);

        $this->actingAs($this->user(Role::Security))
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'REJECTED',
            ])->assertConflict();

        $this->assertSame(
            ApprovalStatus::Pending,
            $approval->refresh()->status
        );

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_invalid_decisions_and_comments_are_rejected(): void
    {
        $approval = $this->approval();

        $this->actingAs($this->user(Role::Security));

        foreach (['PENDING', 'INVALID', 'approved', null, []] as $decision) {
            $this->postJson($this->decisionUrl($approval), [
                'decision' => $decision,
            ])
                ->assertUnprocessable()
                ->assertJsonValidationErrors('decision');
        }

        foreach ([str_repeat('a', 2001), ['invalid'], "abc\x00def"] as $comment) {
            $this->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
                'comment' => $comment,
            ])
                ->assertUnprocessable()
                ->assertJsonValidationErrors('comment');
        }

        $this->assertSame(
            ApprovalStatus::Pending,
            $approval->refresh()->status
        );

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_client_cannot_override_protected_fields(): void
    {
        $approval = $this->approval();

        $this->actingAs($this->user(Role::Security));

        foreach ([
            'decided_by' => 999,
            'decided_at' => '2026-01-01T00:00:00Z',
            'status' => 'APPROVED',
            'incident_id' => 999,
            'action' => 'Modified action',
            'risk' => 'LOW',
            'evidence' => 'Modified evidence',
        ] as $field => $value) {
            $this->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
                $field => $value,
            ])
                ->assertUnprocessable()
                ->assertJsonValidationErrors($field);
        }

        $this->assertSame(
            ApprovalStatus::Pending,
            $approval->refresh()->status
        );

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_decision_is_rolled_back_when_audit_fails(): void
    {
        $approval = $this->approval();

        $this->audit->failNextWrites();

        $this->actingAs($this->user(Role::Security))
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
                'comment' => 'Must not be persisted.',
            ])->assertStatus(500);

        $approval->refresh();

        $this->assertSame(ApprovalStatus::Pending, $approval->status);
        $this->assertNull($approval->decided_by);
        $this->assertNull($approval->decided_at);
        $this->assertNull($approval->comment);

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_role_is_rechecked_before_decision(): void
    {
        $user = $this->user(Role::Security);
        $approval = $this->approval();

        $this->actingAs($user);

        User::query()->whereKey($user->id)->update([
            'role' => Role::Devops->value,
        ]);

        $this->postJson($this->decisionUrl($approval), [
            'decision' => 'APPROVED',
        ])->assertForbidden();

        $this->assertSame(
            ApprovalStatus::Pending,
            $approval->refresh()->status
        );

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_account_status_is_rechecked_before_decision(): void
    {
        $user = $this->user(Role::Security);
        $approval = $this->approval();

        $this->actingAs($user);

        User::query()->whereKey($user->id)->update([
            'status' => UserStatus::Inactive->value,
        ]);

        $this->postJson($this->decisionUrl($approval), [
            'decision' => 'APPROVED',
        ])->assertUnauthorized();

        $this->assertSame(
            ApprovalStatus::Pending,
            $approval->refresh()->status
        );

        $this->audit->assertNotRecorded(AuditAction::ApprovalDecided);
    }

    public function test_decision_audit_contains_only_expected_details(): void
    {
        $user = $this->user(Role::Security);

        $approval = $this->approval(attributes: [
            'evidence' => 'Sensitive evidence',
        ]);

        $this->actingAs($user)
            ->postJson($this->decisionUrl($approval), [
                'decision' => 'APPROVED',
                'comment' => 'Sensitive comment',
            ])->assertOk();

        $record = $this->audit->assertRecorded(
            AuditAction::ApprovalDecided
        );

        $this->assertSame((string) $user->id, $record->actorId);
        $this->assertSame((string) $approval->id, $record->subjectId);

        $this->assertSame([
            'incident_id' => $approval->incident_id,
            'previous_status' => 'PENDING',
            'new_status' => 'APPROVED',
        ], $record->details);
    }

    public function test_decision_date_sort_places_null_values_last(): void
    {
        $pending = $this->approval();

        $older = $this->approval(attributes: [
            'status' => ApprovalStatus::Approved,
            'decided_at' => now()->subMinutes(10),
        ]);

        $newer = $this->approval(attributes: [
            'status' => ApprovalStatus::Rejected,
            'decided_at' => now()->subMinute(),
        ]);

        $this->actingAs($this->user(Role::Admin));

        $this->getJson(self::URL.'?sort_by=decided_at&sort_direction=asc')
            ->assertOk()
            ->assertJsonPath('data.0.id', $older->id)
            ->assertJsonPath('data.1.id', $newer->id)
            ->assertJsonPath('data.2.id', $pending->id);

        $this->getJson(self::URL.'?sort_by=decided_at&sort_direction=desc')
            ->assertOk()
            ->assertJsonPath('data.0.id', $newer->id)
            ->assertJsonPath('data.1.id', $older->id)
            ->assertJsonPath('data.2.id', $pending->id);
    }
}
