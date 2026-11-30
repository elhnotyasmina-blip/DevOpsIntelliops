<?php

namespace App\Modules\Sources\Services;

class EventContentHasher
{
    /**
     * @param  array<string, mixed>  $content
     */
    public function hash(array $content): string
    {
        return hash(
            'sha256',
            json_encode(
                $this->normalize($content),
                JSON_THROW_ON_ERROR | JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION
            )
        );
    }

    private function normalize(mixed $value): mixed
    {
        if ($value instanceof \stdClass) {
            $properties = get_object_vars($value);
            ksort($properties, SORT_STRING);

            foreach ($properties as $key => $item) {
                $properties[$key] = $this->normalize($item);
            }

            return (object) $properties;
        }

        if (! is_array($value)) {
            return $value;
        }

        if (! array_is_list($value)) {
            ksort($value, SORT_STRING);
        }

        foreach ($value as $key => $item) {
            $value[$key] = $this->normalize($item);
        }

        return $value;
    }
}
