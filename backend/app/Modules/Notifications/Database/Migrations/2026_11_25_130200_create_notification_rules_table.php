<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Regles de routage de l'agent 3 : quel canal pour quel incident.
     * Destinataires : les utilisateurs du role responsable du type d'incident.
     */
    public function up(): void
    {
        Schema::create('notification_rules', function (Blueprint $table) {
            $table->id();
            // null = tous les types d'incident
            $table->string('incident_type', 30)->nullable()->index();
            $table->string('min_severity', 10);
            $table->string('channel', 20);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('notification_rules');
    }
};
