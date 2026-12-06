<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * V1 : une seule source par outil. Le contrat d'echange designe la source par son type
     * ("source": "DOCKER") : le backend doit retrouver une ligne et une seule.
     */
    public function up(): void
    {
        Schema::table('sources', function (Blueprint $table) {
            $table->dropIndex(['type']);
            $table->unique('type');
        });
    }

    public function down(): void
    {
        Schema::table('sources', function (Blueprint $table) {
            $table->dropUnique(['type']);
            $table->index('type');
        });
    }
};
