<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Contrat d'echange : colonnes pour tous les champs de l'Evenement envoye par l'agent 1
     * (agents/app/contracts/event.py).
     */
    public function up(): void
    {
        Schema::table('events', function (Blueprint $table) {
            // Identifiant de l'evenement dans la source : cle de dedoublonnage avec source_id
            $table->string('origin_id', 256)->nullable()->after('external_id');
            // Moment de la collecte par l'agent 1 (occurred_at = moment ou le probleme s'est produit)
            $table->timestamp('collected_at')->nullable()->after('occurred_at');
            // Etat signale par la source (NEW, FIRING, RESOLVED), distinct de status
            $table->string('source_status', 20)->nullable()->after('status');
            // Avertissements de l'agent 1 (SUSPECTED_INJECTION, TRUNCATED)
            $table->json('flags')->nullable()->after('source_status');
            // Reference vers le contenu brut conserve par les agents
            $table->string('raw_ref')->nullable()->after('payload');
            // Suivi de bout en bout : logs, audit, notifications
            $table->string('trace_id', 100)->nullable()->index()->after('raw_ref');
        });

        // Lignes existantes, creees avant le contrat : valeurs deduites des colonnes deja presentes
        DB::table('events')->update([
            'origin_id' => DB::raw('external_id'),
            'collected_at' => DB::raw('occurred_at'),
            'source_status' => 'NEW',
            'flags' => '[]',
        ]);

        Schema::table('events', function (Blueprint $table) {
            $table->string('origin_id', 256)->nullable(false)->change();
            $table->timestamp('collected_at')->nullable(false)->change();
            $table->string('source_status', 20)->nullable(false)->change();
            $table->json('flags')->nullable(false)->change();

            // Une meme source ne peut pas envoyer deux fois le meme evenement
            $table->unique(['source_id', 'origin_id']);
        });

        // raw_ref et trace_id restent nullables : obligatoires a la reception par l'API,
        // mais inconnus pour les lignes creees avant le contrat.
    }

    public function down(): void
    {
        Schema::table('events', function (Blueprint $table) {
            $table->dropUnique(['source_id', 'origin_id']);
            $table->dropIndex(['trace_id']);
            $table->dropColumn(['origin_id', 'collected_at', 'source_status', 'flags', 'raw_ref', 'trace_id']);
        });
    }
};
