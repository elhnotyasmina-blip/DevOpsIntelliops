<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Evenement normalise par l'agent 1 (format commun du contrat d'echange).
     */
    public function up(): void
    {
        Schema::create('events', function (Blueprint $table) {
            $table->id();
            $table->string('external_id', 50)->unique();
            // Un evenement fait partie de l'historique : on desactive une source, on ne la supprime pas
            $table->foreignId('source_id')->constrained()->restrictOnDelete();
            $table->timestamp('occurred_at')->index();
            $table->string('component', 100);
            $table->string('environment', 20);
            $table->string('event_type', 30)->index();
            $table->string('log_level', 20)->nullable();
            $table->string('severity', 10)->index();
            $table->text('message');
            $table->string('status', 20)->default('NEW')->index();
            // Empreinte pour le dedoublonnage et la correlation (agent 2)
            $table->string('fingerprint', 64)->nullable()->index();
            // Donnee brute, secrets deja masques par l'agent 1
            $table->json('payload')->nullable();
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('events');
    }
};
