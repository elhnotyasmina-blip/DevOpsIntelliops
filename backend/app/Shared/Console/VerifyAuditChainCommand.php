<?php

namespace App\Shared\Console;

use App\Shared\Audit\AuditChain;
use App\Shared\Audit\AuditVerificationLog;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\Log;

/**
 * Verifie que personne n'a modifie ni supprime de ligne du journal d'audit.
 * Code de sortie 1 et log CRITICAL si une ligne est alteree. Le resultat est garde pour
 * Prometheus (AuditVerificationLog) : alertes AuditLogAltered et AuditNotVerified.
 */
class VerifyAuditChainCommand extends Command
{
    protected $signature = 'audit:verify';

    protected $description = "Verifie l'integrite du journal d'audit (lignes modifiees ou supprimees)";

    public function handle(AuditChain $chain, AuditVerificationLog $verifications): int
    {
        $problems = $chain->problems();

        if ($problems === []) {
            $verifications->record(0);
            $this->info(sprintf("Journal d'audit intact (%d lignes).", $chain->count()));

            return self::SUCCESS;
        }

        foreach ($problems as $problem) {
            $this->error(sprintf('Ligne %d : %s', $problem['id'], $problem['problem']->label()));
        }

        $this->error(sprintf("Journal d'audit ALTERE : %d ligne(s) en cause.", count($problems)));
        Log::critical("Journal d'audit altere", ['lignes' => array_map(
            fn (array $problem): array => ['id' => $problem['id'], 'problem' => $problem['problem']->value],
            $problems,
        )]);
        // Apres le log : il doit exister meme si le cache est indisponible
        $verifications->record(count($problems));

        return self::FAILURE;
    }
}
