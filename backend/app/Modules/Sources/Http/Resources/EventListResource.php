<?php

namespace App\Modules\Sources\Http\Resources;

use App\Modules\Sources\Enums\EventFlag;
use App\Modules\Sources\Models\Event;
use Illuminate\Http\Request;
use Illuminate\Http\Resources\Json\JsonResource;

/**
 * @mixin Event
 */
class EventListResource extends JsonResource
{
    /**
     * @return array<string, mixed>
     */
    public function toArray(Request $request): array
    {
        return [
            'id' => $this->id,
            'external_id' => $this->external_id,
            'source' => [
                'id' => $this->source->id,
                'name' => $this->source->name,
                'type' => $this->source->type->value,
            ],
            'component' => $this->component,
            'environment' => $this->environment->value,
            'event_type' => $this->event_type->value,
            'severity' => $this->severity->value,
            'status' => $this->status->value,
            'source_status' => $this->source_status->value,
            'message' => $this->message,
            'flags' => $this->flags
                ->map(fn (EventFlag $flag): string => $flag->value)
                ->values()
                ->all(),
            'occurred_at' => $this->occurred_at->utc()->toIso8601ZuluString(),
            'collected_at' => $this->collected_at->utc()->toIso8601ZuluString(),
        ];
    }
}
