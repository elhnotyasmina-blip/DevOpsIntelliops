<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Historique des statuts d'un incident (pris en charge, resolu, clos, rouvert) :
     * affiche dans la chronologie aux membres de l'espace. Le journal d'audit garde
     * sa propre trace (INCIDENT_STATUS_CHANGED), reservee a l'administrateur.
     */
    public function up(): void
    {
        Schema::create('incident_status_changes', function (Blueprint $table) {
            $table->id();
            $table->foreignId('incident_id')->constrained()->cascadeOnDelete();
            $table->string('from_status', 20);
            $table->string('to_status', 20);
            $table->foreignId('changed_by')->nullable()->constrained('users')->nullOnDelete();
            $table->timestamp('changed_at');

            $table->index(['incident_id', 'changed_at']);
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('incident_status_changes');
    }
};
