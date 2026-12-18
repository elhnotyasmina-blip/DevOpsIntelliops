<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Colonnes de la page Notifications.
     *
     * - alert_id : identique pour tous les envois d'une meme alerte (email + dashboard...).
     *   La page affiche une seule ligne par alerte et par destinataire.
     * - severity, incident_type : copies de l'incident au moment de l'envoi. La notification
     *   montre ce qui a ete annonce, meme si l'incident change ensuite.
     * - read_at : lecture par le destinataire.
     */
    public function up(): void
    {
        Schema::table('notification_logs', function (Blueprint $table) {
            $table->uuid('alert_id')->nullable();
            $table->string('severity', 10)->nullable();
            $table->string('incident_type', 30)->nullable();
            $table->foreignId('approval_id')->nullable()->constrained()->nullOnDelete();
            $table->unsignedSmallInteger('attempts')->default(1);
            $table->timestamp('read_at')->nullable();
        });

        // Lignes existantes : chacune devient une alerte a elle seule
        DB::statement(<<<'SQL'
            UPDATE notification_logs
            SET alert_id = gen_random_uuid(),
                severity = incidents.severity,
                incident_type = incidents.type
            FROM incidents
            WHERE incidents.id = notification_logs.incident_id
            SQL);

        Schema::table('notification_logs', function (Blueprint $table) {
            $table->uuid('alert_id')->nullable(false)->change();
            $table->string('severity', 10)->nullable(false)->change();
            $table->string('incident_type', 30)->nullable(false)->change();

            $table->index(['alert_id', 'user_id']);
            $table->index(['user_id', 'read_at']);
        });
    }

    public function down(): void
    {
        Schema::table('notification_logs', function (Blueprint $table) {
            $table->dropIndex(['alert_id', 'user_id']);
            $table->dropIndex(['user_id', 'read_at']);
            $table->dropConstrainedForeignId('approval_id');
            $table->dropColumn(['alert_id', 'severity', 'incident_type', 'attempts', 'read_at']);
        });
    }
};
