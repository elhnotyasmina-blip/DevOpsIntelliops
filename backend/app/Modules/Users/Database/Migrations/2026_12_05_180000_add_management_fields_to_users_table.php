<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('users', function (Blueprint $table) {
            $table->string('status', 20)
                ->default('ACTIVE')
                ->index();

            $table->boolean('has_activated')
                ->default(true);

            $table->timestamp('activated_at')
                ->nullable();

            $table->timestamp('last_login_at')
                ->nullable();

            $table->foreignId('created_by')
                ->nullable()
                ->constrained('users')
                ->nullOnDelete();
        });

        DB::statement("
            ALTER TABLE users
            ADD CONSTRAINT users_status_check
            CHECK (status IN ('ACTIVE', 'PENDING', 'INACTIVE'))
        ");

        DB::statement("
            ALTER TABLE users
            ADD CONSTRAINT users_activation_status_check
            CHECK (
                (status = 'ACTIVE' AND has_activated = true)
                OR (status = 'PENDING' AND has_activated = false)
                OR status = 'INACTIVE'
            )
        ");

        DB::statement('
            ALTER TABLE users
            ADD CONSTRAINT users_activation_date_check
            CHECK (has_activated = true OR activated_at IS NULL)
        ');
    }

    public function down(): void
    {
        DB::statement('ALTER TABLE users DROP CONSTRAINT users_activation_date_check');

        DB::statement('ALTER TABLE users DROP CONSTRAINT users_activation_status_check');

        DB::statement('ALTER TABLE users DROP CONSTRAINT users_status_check');

        Schema::table('users', function (Blueprint $table) {
            $table->dropConstrainedForeignId('created_by');

            $table->dropIndex(['status']);

            $table->dropColumn([
                'status',
                'has_activated',
                'activated_at',
                'last_login_at',
            ]);
        });
    }
};
