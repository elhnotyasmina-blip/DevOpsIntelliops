<?php

namespace App\Modules\Dashboard\Http\Controllers\Api;

use App\Modules\Dashboard\Http\Resources\DashboardResource;
use App\Modules\Dashboard\Services\DashboardService;
use App\Shared\Http\Controllers\Controller;
use Illuminate\Http\JsonResponse;
use Illuminate\Http\Request;

class DashboardController extends Controller
{
    public function show(Request $request, DashboardService $service): DashboardResource
    {
        $user = $request->user();

        abort_if($user === null, 401);
        abort_unless($user->hasAnyRole(), 403);

        return new DashboardResource($service->read($user));
    }

    public function health(DashboardService $service): JsonResponse
    {
        return response()->json([
            'data' => $service->health(),
        ]);
    }
}
