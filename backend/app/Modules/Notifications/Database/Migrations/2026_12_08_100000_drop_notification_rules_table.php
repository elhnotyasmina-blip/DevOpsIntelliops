<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Regles de notification retirees (decision du 8 decembre 2026) : l'agent 3 choisit
     * lui-meme le canal et les destinataires, dans son code. Une table que l'administrateur
     * remplirait sans que l'agent 3 la lise donnerait l'illusion d'un reglage.
     * L'historique des envois (notification_logs) reste.
     */
    public function up(): void
    {
        Schema::dropIfExists('notification_rules');
    }

    /**
     * Table recreee vide, telle qu'apres 2026_11_28_100003 (valeurs en MAJUSCULES).
     */
    public function down(): void
    {
        Schema::create('notification_rules', function (Blueprint $table) {
            $table->id();
            $table->string('incident_type', 30)->nullable()->index();
            $table->string('min_severity', 10);
            $table->string('channel', 20);
            $table->boolean('is_active')->default(true);
            $table->timestamps();
        });
    }
};
