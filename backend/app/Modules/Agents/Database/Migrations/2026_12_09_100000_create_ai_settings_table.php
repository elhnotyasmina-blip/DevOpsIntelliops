<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Reglages de l'IA choisis par l'administrateur : une seule ligne (id = 1).
     * Aujourd'hui seulement le fournisseur du LLM ; tout le reste de l'IA est dans le .env
     * ou dans la configuration des agents (docs/architecture/parametres.md).
     * Ollama par defaut : les donnees ne quittent pas notre reseau.
     */
    public function up(): void
    {
        Schema::create('ai_settings', function (Blueprint $table) {
            $table->id();
            $table->string('llm_provider', 20)->default('OLLAMA');
            $table->foreignId('updated_by')->nullable()->constrained('users')->nullOnDelete();
            $table->timestamps();
        });

        // Une seule ligne, et seulement les fournisseurs connus, verifies par PostgreSQL lui-meme
        DB::statement('ALTER TABLE ai_settings ADD CONSTRAINT ai_settings_single_row CHECK (id = 1)');
        DB::statement("ALTER TABLE ai_settings ADD CONSTRAINT ai_settings_llm_provider CHECK (llm_provider IN ('OLLAMA', 'OPENAI'))");

        DB::table('ai_settings')->insert([
            'id' => 1,
            'llm_provider' => 'OLLAMA',
            'created_at' => now(),
            'updated_at' => now(),
        ]);
    }

    public function down(): void
    {
        Schema::dropIfExists('ai_settings');
    }
};
