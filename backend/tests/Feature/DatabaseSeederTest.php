<?php

namespace Tests\Feature;

use App\Modules\Incidents\Models\Approval;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Notifications\Models\NotificationRule;
use App\Modules\Sources\Enums\SourceType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use Database\Seeders\DatabaseSeeder;
use Illuminate\Foundation\Testing\RefreshDatabase;
use Tests\TestCase;

class DatabaseSeederTest extends TestCase
{
    use RefreshDatabase;

    public function test_seeding_twice_creates_no_duplicates(): void
    {
        $this->seed(DatabaseSeeder::class);
        $this->seed(DatabaseSeeder::class);

        $this->assertSame(count(Role::cases()), User::count());
        $this->assertSame(count(SourceType::cases()), Source::count());
        $this->assertSame(3, NotificationRule::count());
    }

    public function test_seeding_creates_no_demo_data(): void
    {
        $this->seed(DatabaseSeeder::class);

        $this->assertSame(0, Event::count());
        $this->assertSame(0, Incident::count());
        $this->assertSame(0, Approval::count());
    }

    public function test_one_account_per_role(): void
    {
        $this->seed(DatabaseSeeder::class);

        $this->assertDatabaseHas('users', ['email' => 'admin@intelliops.local', 'role' => 'ADMIN']);
        $this->assertDatabaseHas('users', ['email' => 'security@intelliops.local', 'role' => 'SECURITY']);
    }

    public function test_seeding_is_refused_in_production(): void
    {
        $this->app->detectEnvironment(fn () => 'production');

        // Appel direct du seeder : teste la protection elle-meme, meme avec --force
        $this->expectException(\RuntimeException::class);
        $this->app->make(DatabaseSeeder::class)->run();
    }
}
