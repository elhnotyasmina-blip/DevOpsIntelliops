<?php

namespace App\Modules\Audit\Metrics;

use App\Shared\Audit\AuditAction;
use App\Shared\Audit\AuditVerificationLog;
use App\Shared\Metrics\Metric;
use App\Shared\Metrics\MetricsCollector;
use Illuminate\Support\Facades\DB;

/**
 * Signaux de securite lus dans le journal d'audit (comptages sur 15 minutes) :
 * connexions refusees (mot de passe devine ?) et agents refuses faute de droit (agent pirate ?).
 * Et resultat de la derniere verification du journal (audit:verify, chaque nuit).
 * Ni compte vise, ni IP : ces details restent dans le journal, consultable par l'administrateur.
 */
final class SecurityMetrics implements MetricsCollector
{
    public function __construct(private readonly AuditVerificationLog $verifications) {}

    public function name(): string
    {
        return 'audit';
    }

    public function collect(): array
    {
        $counts = DB::table('audit.audit_logs')
            ->where('occurred_at', '>=', now()->subMinutes(15))
            ->whereIn('action', [AuditAction::UserLoginFailed->value, AuditAction::AgentScopeDenied->value])
            ->selectRaw('action, COUNT(*) AS total')
            ->groupBy('action')
            ->pluck('total', 'action');

        $last = $this->verifications->last();

        // Jamais verifie : pas de valeur pour les lignes alterees (0 voudrait dire "intact")
        $altered = Metric::gauge('intelliops_audit_altered_rows', 'Lignes modifiees ou supprimees trouvees par la derniere verification du journal d\'audit.');
        if ($last !== null) {
            $altered->set([], $last['altered_rows']);
        }

        return [
            $altered,
            Metric::gauge('intelliops_audit_last_verification_timestamp_seconds', 'Date de la derniere verification du journal d\'audit (0 : jamais).')
                ->set([], $last['at'] ?? 0),
            Metric::gauge('intelliops_login_failures_15m', 'Connexions refusees (USER_LOGIN_FAILED) sur les 15 dernieres minutes.')
                ->set([], (int) $counts->get(AuditAction::UserLoginFailed->value, 0)),
            Metric::gauge('intelliops_agent_scope_denied_15m', 'Appels d\'agents refuses faute de droit (AGENT_SCOPE_DENIED) sur les 15 dernieres minutes.')
                ->set([], (int) $counts->get(AuditAction::AgentScopeDenied->value, 0)),
        ];
    }
}
