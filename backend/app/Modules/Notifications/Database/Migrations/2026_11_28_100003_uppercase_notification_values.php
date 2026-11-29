<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    /**
     * Contrat d'echange : toutes les valeurs fixes en MAJUSCULES
     * (email -> EMAIL, pending -> PENDING, vulnerability -> VULNERABILITY...).
     * upper(NULL) reste NULL : une regle sans type d'incident le reste.
     */
    public function up(): void
    {
        DB::table('notification_rules')->update([
            'incident_type' => DB::raw('upper(incident_type)'),
            'channel' => DB::raw('upper(channel)'),
        ]);
        DB::table('notification_logs')->update([
            'channel' => DB::raw('upper(channel)'),
            'status' => DB::raw('upper(status)'),
        ]);

        Schema::table('notification_logs', fn (Blueprint $table) => $table->string('status', 20)->default('PENDING')->change());
    }

    public function down(): void
    {
        Schema::table('notification_logs', fn (Blueprint $table) => $table->string('status', 20)->default('pending')->change());

        DB::table('notification_rules')->update([
            'incident_type' => DB::raw('lower(incident_type)'),
            'channel' => DB::raw('lower(channel)'),
        ]);
        DB::table('notification_logs')->update([
            'channel' => DB::raw('lower(channel)'),
            'status' => DB::raw('lower(status)'),
        ]);
    }
};
