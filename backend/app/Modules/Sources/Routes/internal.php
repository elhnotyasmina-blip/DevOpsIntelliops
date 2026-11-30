<?php

use App\Modules\Sources\Http\Controllers\Internal\EventController;
use Illuminate\Support\Facades\Route;

Route::post('events', [EventController::class, 'store'])
    ->middleware('agent.jwt:events:write');