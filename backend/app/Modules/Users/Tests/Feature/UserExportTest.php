<?php

namespace App\Modules\Users\Tests\Feature;

use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Audit\AuditAction;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Illuminate\Testing\TestResponse;
use Symfony\Component\HttpFoundation\Response;
use Tests\TestCase;

class UserExportTest extends TestCase
{
    use RefreshDatabase;

    private const ENDPOINT = '/api/v1/users/export';

    private const HEADER = [
        'ID',
        'Full name',
        'Email',
        'Role',
        'Status',
        'Created at',
        'Activated at',
        'Last login',
    ];

    protected function setUp(): void
    {
        parent::setUp();

        config(['sanctum.stateful' => ['localhost:8080']]);

        $this->withHeader('Origin', 'http://localhost:8080');
    }

    private function admin(): User
    {
        return User::factory()->active()->create([
            'role' => Role::Admin,
            'name' => 'Administrator',
        ]);
    }

    /**
     * @param  TestResponse<Response>  $response
     * @return list<array<int, string|null>>
     */
    private function csvRows(TestResponse $response): array
    {
        $content = $response->streamedContent();

        $this->assertStringStartsWith(
            "\xEF\xBB\xBF",
            $content,
        );

        $stream = fopen('php://temp', 'w+b');

        if ($stream === false) {
            $this->fail('Unable to open CSV test stream.');
        }

        try {
            fwrite($stream, substr($content, 3));

            rewind($stream);

            $rows = [];

            while (
                ($row = fgetcsv($stream, 0, ',', '"', '')) !== false
            ) {
                $rows[] = $row;
            }

            return $rows;
        } finally {
            fclose($stream);
        }
    }

    public function test_guest_cannot_export_users(): void
    {
        $this->getJson(self::ENDPOINT)
            ->assertUnauthorized();
    }

    public function test_non_admin_roles_cannot_export_users(): void
    {
        foreach (Role::cases() as $role) {
            if ($role === Role::Admin) {
                continue;
            }

            $user = User::factory()->active()->create([
                'role' => $role,
            ]);

            $this->actingAs($user)
                ->getJson(self::ENDPOINT)
                ->assertForbidden();
        }
    }

    public function test_user_without_role_cannot_export_users(): void
    {
        $user = User::factory()->active()->create([
            'role' => null,
        ]);

        $this->actingAs($user)
            ->getJson(self::ENDPOINT)
            ->assertForbidden();
    }

    public function test_inactive_admin_cannot_export_users(): void
    {
        $admin = User::factory()->inactive()->create([
            'role' => Role::Admin,
        ]);

        $this->actingAs($admin)
            ->getJson(self::ENDPOINT)
            ->assertUnauthorized();
    }

    public function test_pending_admin_cannot_export_users(): void
    {
        $admin = User::factory()->pending()->create([
            'role' => Role::Admin,
        ]);

        $this->actingAs($admin)
            ->getJson(self::ENDPOINT)
            ->assertUnauthorized();
    }

    public function test_admin_can_download_csv(): void
    {
        $response = $this->actingAs($this->admin())
            ->getJson(self::ENDPOINT);

        $response->assertOk()
            ->assertHeader(
                'Content-Type',
                'text/csv; charset=UTF-8',
            )
            ->assertHeader(
                'X-Content-Type-Options',
                'nosniff',
            );

        $this->assertStringContainsString(
            'attachment;',
            (string) $response->headers->get(
                'Content-Disposition',
            ),
        );

        $this->assertStringContainsString(
            'intelliops-users-',
            (string) $response->headers->get(
                'Content-Disposition',
            ),
        );

        $this->assertStringContainsString(
            'no-store',
            (string) $response->headers->get(
                'Cache-Control',
            ),
        );

        $this->assertSame(
            self::HEADER,
            $this->csvRows($response)[0],
        );
    }

    public function test_export_contains_all_matching_users(): void
    {
        $admin = $this->admin();

        User::factory()->count(25)->create();

        $response = $this->actingAs($admin)
            ->getJson(self::ENDPOINT.'?page=2&per_page=10')
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertCount(27, $rows);

        $ids = array_column(array_slice($rows, 1), 0);

        $this->assertCount(26, array_unique($ids));
    }

    public function test_export_contains_only_allowed_columns(): void
    {
        $admin = $this->admin();

        $user = User::factory()->active()->create([
            'name' => 'Export Target',
            'email' => 'export@example.com',
            'role' => Role::Backend,
            'remember_token' => 'private-remember-token',
        ]);

        $response = $this->actingAs($admin)
            ->getJson(self::ENDPOINT.'?search=Export Target')
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertCount(2, $rows);
        $this->assertSame(self::HEADER, $rows[0]);

        $this->assertSame([
            (string) $user->id,
            $user->name,
            $user->email,
            'BACKEND',
            'ACTIVE',
            $user->created_at?->toISOString() ?? '',
            $user->activated_at?->toISOString() ?? '',
            $user->last_login_at?->toISOString() ?? '',
        ], $rows[1]);
    }

    public function test_export_supports_combined_filters(): void
    {
        $admin = $this->admin();

        $target = User::factory()
            ->role(Role::Devops)
            ->pending()
            ->create([
                'name' => 'Target Engineer',
            ]);

        User::factory()
            ->role(Role::Devops)
            ->active()
            ->create([
                'name' => 'Target Active',
            ]);

        User::factory()
            ->role(Role::Backend)
            ->pending()
            ->create([
                'name' => 'Target Backend',
            ]);

        User::factory()
            ->role(Role::Devops)
            ->pending()
            ->create([
                'name' => 'Other Engineer',
            ]);

        $response = $this->actingAs($admin)
            ->getJson(
                self::ENDPOINT
                .'?search=TARGET&role=DEVOPS&status=PENDING',
            )
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertCount(2, $rows);
        $this->assertSame(
            (string) $target->id,
            $rows[1][0],
        );
    }

    public function test_export_supports_email_search(): void
    {
        $admin = $this->admin();

        $target = User::factory()->create([
            'email' => 'unique.export@example.com',
        ]);

        $response = $this->actingAs($admin)
            ->getJson(
                self::ENDPOINT.'?search=UNIQUE.EXPORT',
            )
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertCount(2, $rows);
        $this->assertSame(
            (string) $target->id,
            $rows[1][0],
        );
    }

    public function test_export_search_escapes_wildcards(): void
    {
        $admin = $this->admin();

        $target = User::factory()->create([
            'name' => 'Team_One',
        ]);

        User::factory()->create([
            'name' => 'TeamXOne',
        ]);

        $response = $this->actingAs($admin)
            ->getJson(self::ENDPOINT.'?search=Team_One')
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertCount(2, $rows);
        $this->assertSame(
            (string) $target->id,
            $rows[1][0],
        );
    }

    public function test_export_supports_users_without_role(): void
    {
        $admin = $this->admin();

        $target = User::factory()->create([
            'role' => null,
        ]);

        $response = $this->actingAs($admin)
            ->getJson(self::ENDPOINT.'?role=NONE')
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertCount(2, $rows);
        $this->assertSame(
            (string) $target->id,
            $rows[1][0],
        );
        $this->assertSame('', $rows[1][3]);
    }

    public function test_export_supports_name_sorting(): void
    {
        $admin = $this->admin();

        User::factory()->create(['name' => 'Ahmed']);
        User::factory()->create(['name' => 'Zineb']);

        $this->actingAs($admin);

        $ascending = $this->csvRows(
            $this->getJson(
                self::ENDPOINT
                .'?sort_by=name&sort_direction=asc',
            )->assertOk(),
        );

        $descending = $this->csvRows(
            $this->getJson(
                self::ENDPOINT
                .'?sort_by=name&sort_direction=desc',
            )->assertOk(),
        );

        $this->assertSame([
            'Administrator',
            'Ahmed',
            'Zineb',
        ], array_column(array_slice($ascending, 1), 1));

        $this->assertSame([
            'Zineb',
            'Ahmed',
            'Administrator',
        ], array_column(array_slice($descending, 1), 1));
    }

    public function test_export_places_null_login_dates_last(): void
    {
        $admin = $this->admin();

        $older = User::factory()->create([
            'last_login_at' => now()->subDays(2),
        ]);

        $recent = User::factory()->create([
            'last_login_at' => now()->subHour(),
        ]);

        $response = $this->actingAs($admin)
            ->getJson(
                self::ENDPOINT
                .'?sort_by=last_login_at&sort_direction=desc',
            )
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertSame([
            (string) $recent->id,
            (string) $older->id,
            (string) $admin->id,
        ], array_column(array_slice($rows, 1), 0));
    }

    public function test_empty_export_contains_only_header(): void
    {
        $response = $this->actingAs($this->admin())
            ->getJson(
                self::ENDPOINT.'?search=nonexistent-user-xyz',
            )
            ->assertOk();

        $this->assertSame(
            [self::HEADER],
            $this->csvRows($response),
        );
    }

    public function test_export_preserves_utf8_and_csv_escaping(): void
    {
        $admin = $this->admin();

        $name = "Élodie, \"Développeuse\"\nمهندسة";

        $user = User::factory()->create([
            'name' => $name,
        ]);

        $response = $this->actingAs($admin)
            ->getJson(
                self::ENDPOINT.'?search=Élodie',
            )
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertCount(2, $rows);
        $this->assertCount(8, $rows[1]);

        $this->assertSame(
            (string) $user->id,
            $rows[1][0],
        );

        $this->assertSame($name, $rows[1][1]);
    }

    public function test_export_neutralizes_formula_injection(): void
    {
        $admin = $this->admin();

        $dangerousNames = [
            '=1+1',
            '+12345',
            '-12345',
            '@SUM(A1:A2)',
            '  =1+1',
            "\t=1+1",
            "\r=1+1",
            "\n=1+1",
            "\u{FEFF}=1+1",
            '＝1+1',
        ];

        foreach ($dangerousNames as $name) {
            User::factory()->create([
                'name' => $name,
            ]);
        }

        $response = $this->actingAs($admin)
            ->getJson(self::ENDPOINT)
            ->assertOk();

        $rows = $this->csvRows($response);

        $names = array_column(array_slice($rows, 1), 1);

        foreach ($dangerousNames as $name) {
            $this->assertContains("'".$name, $names);
        }

        $this->assertContains('Administrator', $names);
    }

    public function test_export_neutralizes_formula_in_email(): void
    {
        $admin = $this->admin();

        User::factory()->create([
            'email' => '+export@example.com',
        ]);

        $response = $this->actingAs($admin)
            ->getJson(self::ENDPOINT.'?search=export@example.com')
            ->assertOk();

        $rows = $this->csvRows($response);

        $this->assertCount(2, $rows);
        $this->assertSame(
            "'+export@example.com",
            $rows[1][2],
        );
    }

    public function test_export_does_not_modify_stored_values(): void
    {
        $admin = $this->admin();

        $user = User::factory()->create([
            'name' => '=1+1',
        ]);

        $response = $this->actingAs($admin)
            ->getJson(self::ENDPOINT)
            ->assertOk();

        $this->csvRows($response);

        $this->assertSame(
            '=1+1',
            $user->refresh()->name,
        );
    }

    public function test_invalid_export_filters_are_rejected(): void
    {
        $this->actingAs($this->admin())
            ->getJson(
                self::ENDPOINT
                .'?role=INVALID&status=INVALID'
                .'&sort_by=password&sort_direction=invalid',
            )
            ->assertUnprocessable()
            ->assertJsonValidationErrors([
                'role',
                'status',
                'sort_by',
                'sort_direction',
            ]);

        $this->audit->assertNotRecorded(
            AuditAction::UsersExported,
        );
    }

    public function test_export_is_audited(): void
    {
        $response = $this->actingAs($this->admin())
            ->getJson(self::ENDPOINT)
            ->assertOk();

        $this->audit->assertRecorded(
            AuditAction::UsersExported,
        );

        $this->csvRows($response);
    }

    public function test_export_is_blocked_when_audit_fails(): void
    {
        $admin = $this->admin();

        $this->audit->failNextWrites();

        $response = $this->actingAs($admin)
            ->getJson(self::ENDPOINT)
            ->assertInternalServerError();

        $this->assertFalse(
            $response->headers->has('Content-Disposition'),
        );
    }

    public function test_export_is_rate_limited(): void
    {
        $this->actingAs($this->admin());

        for ($i = 0; $i < 10; $i++) {
            $response = $this->getJson(self::ENDPOINT)
                ->assertOk();

            $this->csvRows($response);
        }

        $this->getJson(self::ENDPOINT)
            ->assertStatus(429);
    }
}
