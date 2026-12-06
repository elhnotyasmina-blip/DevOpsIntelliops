<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    /**
     * Contrat d'echange : valeurs en MAJUSCULES et en mots complets
     * (dev -> DEVELOPMENT, test -> TEST, production -> PRODUCTION).
     */
    public function up(): void
    {
        DB::table('events')->update(['environment' => DB::raw(
            "case environment when 'dev' then 'DEVELOPMENT' else upper(environment) end"
        )]);
    }

    public function down(): void
    {
        DB::table('events')->update(['environment' => DB::raw(
            "case environment when 'DEVELOPMENT' then 'dev' else lower(environment) end"
        )]);
    }
};
