<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Structure "Analyse" du contrat d'echange : resultat de l'agent 2 (regle ou LLM + RAG).
     */
    public function up(): void
    {
        Schema::create('analyses', function (Blueprint $table) {
            $table->id();
            $table->foreignId('incident_id')->constrained()->cascadeOnDelete();
            $table->string('method', 10);
            $table->text('summary');
            $table->text('probable_cause')->nullable();
            $table->text('recommendation')->nullable();
            // Confiance du LLM entre 0 et 1 (seuil de confiance)
            $table->decimal('confidence', 3, 2)->nullable();
            $table->string('llm_model', 100)->nullable();
            // Documents RAG cites a l'appui du diagnostic
            $table->json('rag_sources')->nullable();
            $table->timestamps();
        });
    }

    public function down(): void
    {
        Schema::dropIfExists('analyses');
    }
};
