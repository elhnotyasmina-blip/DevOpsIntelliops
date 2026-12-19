<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Contrat d'echange : toutes les valeurs fixes en MAJUSCULES
     * (vulnerability -> VULNERABILITY, open -> OPEN, llm -> LLM...).
     */
    public function up(): void
    {
        DB::table('incidents')->update([
            'type' => DB::raw('upper(type)'),
            'status' => DB::raw('upper(status)'),
            'environment' => DB::raw("case environment when 'dev' then 'DEVELOPMENT' else upper(environment) end"),
        ]);
        DB::table('analyses')->update(['method' => DB::raw('upper(method)')]);
        DB::table('approvals')->update(['status' => DB::raw('upper(status)')]);

        Schema::table('incidents', fn (Blueprint $table) => $table->string('status', 20)->default('OPEN')->change());
        Schema::table('approvals', fn (Blueprint $table) => $table->string('status', 20)->default('PENDING')->change());
    }

    public function down(): void
    {
        Schema::table('incidents', fn (Blueprint $table) => $table->string('status', 20)->default('open')->change());
        Schema::table('approvals', fn (Blueprint $table) => $table->string('status', 20)->default('pending')->change());

        DB::table('incidents')->update([
            'type' => DB::raw('lower(type)'),
            'status' => DB::raw('lower(status)'),
            'environment' => DB::raw("case environment when 'DEVELOPMENT' then 'dev' else lower(environment) end"),
        ]);
        DB::table('analyses')->update(['method' => DB::raw('lower(method)')]);
        DB::table('approvals')->update(['status' => DB::raw('lower(status)')]);
    }
};
