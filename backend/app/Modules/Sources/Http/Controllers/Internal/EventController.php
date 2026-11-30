<?php

namespace App\Modules\Sources\Http\Controllers\Internal;

use Illuminate\Http\JsonResponse;

class EventController
{
    public function store(): JsonResponse
    {
        return response()->json([
            'message' => 'Event ingestion is not implemented yet.',
        ], 501);
    }
}