<?php

use Illuminate\Support\Facades\Route;

Route::get('fixture-public', fn () => response()->noContent());
