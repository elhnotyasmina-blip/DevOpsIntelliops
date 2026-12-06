<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Support\Facades\DB;

return new class extends Migration
{
    /**
     * Contrat d'echange : toutes les valeurs fixes en MAJUSCULES (admin -> ADMIN).
     */
    public function up(): void
    {
        DB::table('users')->whereNotNull('role')->update(['role' => DB::raw('upper(role)')]);
    }

    public function down(): void
    {
        DB::table('users')->whereNotNull('role')->update(['role' => DB::raw('lower(role)')]);
    }
};
