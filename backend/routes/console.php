<?php

use Illuminate\Foundation\Inspiring;
use Illuminate\Support\Facades\Artisan;
use Illuminate\Support\Facades\Schedule;

Artisan::command('inspire', function () {
    $this->comment(Inspiring::quote());
})->purpose('Display an inspiring quote');

// Taches planifiees : lancees par le conteneur "backend-scheduler" (php artisan schedule:work)

// Journal d'audit : une ligne modifiee ou supprimee est detectee chaque nuit
// (code de sortie 1 + log CRITICAL "Journal d'audit altere"). Heure UTC.
Schedule::command('audit:verify')
    ->dailyAt('02:00')
    ->withoutOverlapping();
