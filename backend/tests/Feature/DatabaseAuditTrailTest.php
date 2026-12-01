<?php

namespace Tests\Feature;

use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditRecord;
use App\Shared\Audit\AuditSubject;
use App\Shared\Audit\AuditTrail;
use App\Shared\Audit\DatabaseAuditTrail;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;
use Tests\Concerns\InteractsWithAuditTable;
use Tests\TestCase;

/**
 * Colonnes ecrites par la vraie implementation. SQLite n'a pas le schema "audit" :
 * une base en memoire est attachee sous ce nom, avec une table simplifiee.
 * Empreintes, chainage et droits : infra/postgres/tests/audit_test.sh (PostgreSQL).
 */
class DatabaseAuditTrailTest extends TestCase
{
    use InteractsWithAuditTable;

    protected function setUp(): void
    {
        parent::setUp();

        $this->createAuditTable();
    }

    public function test_the_application_uses_the_database_journal_outside_tests(): void
    {
        // Application neuve, sans le remplacement fait par Tests\TestCase
        $app = $this->createApplication();

        $this->assertInstanceOf(DatabaseAuditTrail::class, $app->make(AuditTrail::class));
    }

    public function test_a_record_is_written_with_its_masked_details(): void
    {
        $request = Request::create('/', 'POST', server: ['REMOTE_ADDR' => '10.1.2.3']);

        (new DatabaseAuditTrail)->record(AuditRecord::user(7, AuditAction::UserLoginSucceeded, $request,
            AuditSubject::User, 7, ['email' => 'élise@example.com', 'password' => 'Secret123!', 'url' => 'a/b']));

        $row = DB::table('audit.audit_logs')->sole();
        $this->assertSame('USER', $row->actor_type);
        $this->assertSame('7', $row->actor_id);
        $this->assertSame('USER_LOGIN_SUCCEEDED', $row->action);
        $this->assertSame('USER', $row->subject_type);
        $this->assertSame('7', $row->subject_id);
        $this->assertSame('10.1.2.3', $row->ip);
        $this->assertSame('{"email":"élise@example.com","password":"***","url":"a/b"}', $row->details);
    }

    public function test_empty_details_are_an_empty_json_object(): void
    {
        (new DatabaseAuditTrail)->record(AuditRecord::system(AuditAction::UserLogout));

        $row = DB::table('audit.audit_logs')->sole();
        $this->assertSame('{}', $row->details);
        $this->assertSame('SYSTEM', $row->actor_type);
        $this->assertNull($row->actor_id);
        $this->assertNull($row->subject_type);
        $this->assertNull($row->ip);
    }
}
