<?php

namespace Database\Seeders;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\AnalysisMethod;
use App\Modules\Incidents\Enums\ApprovalStatus;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Sources\Enums\EventStatus;
use App\Modules\Sources\Enums\EventType;
use App\Modules\Sources\Models\Event;
use App\Modules\Sources\Models\Source;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Database\Seeder;
use Illuminate\Support\Facades\DB;

/**
 * Scenario B du sujet (vulnerabilite) pour le tableau de bord de dev :
 * evenement Trivy -> incident -> analyse RAG/LLM -> validation humaine en attente.
 * Hors des modules : il relie plusieurs modules, ce qu'aucun module ne peut faire seul.
 */
class DemoScenarioSeeder extends Seeder
{
    public function run(): void
    {
        $source = Source::where('name', 'TRIVY')->firstOrFail();

        $event = Event::updateOrCreate(['external_id' => 'EVT-00125'], [
            'source_id' => $source->id,
            'occurred_at' => now()->subMinutes(30),
            'component' => 'backend',
            'environment' => Environment::Production,
            'event_type' => EventType::Vulnerability,
            'log_level' => 'ERROR',
            'severity' => Severity::Critical,
            'message' => 'Vulnerabilite de securite detectee dans la bibliotheque lib 1.2.3',
            'status' => EventStatus::Analyzed,
            'fingerprint' => hash('sha256', 'TRIVY|backend|lib 1.2.3'),
            'payload' => ['package' => 'lib', 'installed' => '1.2.3', 'fixed' => '1.2.4'],
        ]);

        $incident = Incident::updateOrCreate(['title' => 'Faille critique dans une dependance du backend'], [
            'type' => IncidentType::Vulnerability,
            'severity' => Severity::High,
            'status' => IncidentStatus::Open,
            'component' => 'backend',
            'environment' => Environment::Production,
            'first_seen_at' => now()->subMinutes(30),
            'last_seen_at' => now()->subMinutes(30),
        ]);

        DB::table('incident_events')->updateOrInsert(
            ['incident_id' => $incident->id, 'event_id' => $event->id],
            ['created_at' => now(), 'updated_at' => now()],
        );

        $incident->analyses()->updateOrCreate(['method' => AnalysisMethod::Llm], [
            'summary' => 'Une dependance du backend contient une vulnerabilite critique corrigee en 1.2.4.',
            'probable_cause' => 'Version de lib non mise a jour depuis la publication du correctif.',
            'recommendation' => 'Mettre a jour lib en 1.2.4 puis reconstruire l\'image backend.',
            'confidence' => '0.88',
            'llm_model' => 'llama3.1:8b',
            'rag_sources' => [['document' => 'runbook-mise-a-jour-dependances.md', 'score' => 0.91]],
        ]);

        $incident->approvals()->updateOrCreate(['action' => 'Reconstruire et redeployer l\'image backend'], [
            'risk' => Severity::High,
            'evidence' => 'Faille CRITICAL avec correctif disponible (Trivy).',
            'status' => ApprovalStatus::Pending,
        ]);
    }
}
