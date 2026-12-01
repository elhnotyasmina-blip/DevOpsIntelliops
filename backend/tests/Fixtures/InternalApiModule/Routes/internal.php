<?php

use App\Shared\Security\AgentIdentity;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\Route;

Route::post('fixture-internal', fn () => response()->noContent());

// Droit exige par la route, et identite de l'agent lue par le code metier
Route::post('fixture-scoped', fn (Request $request) => response()->json([
    'client_id' => AgentIdentity::fromRequest($request)->clientId,
]))->middleware('agent.jwt:fixture:write');

// Meme droit que la future route des evenements : reserve a l'agent 1
Route::post('fixture-events', fn (Request $request) => response()->json([
    'client_id' => AgentIdentity::fromRequest($request)->clientId,
]))->middleware('agent.jwt:events:write');
