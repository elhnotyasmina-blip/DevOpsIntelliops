<?php

namespace App\Modules\Sources\Http\Resources;

use App\Modules\Sources\Models\Event;
use Illuminate\Http\Request;

/**
 * @mixin Event
 */
class EventDetailResource extends EventListResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        return array_merge(parent::toArray($request), [
            'origin_id' => $this->origin_id,
            'log_level' => $this->log_level,
            'fingerprint' => $this->fingerprint,
            'trace_id' => $this->trace_id,
        ]);
    }
}
