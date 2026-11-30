<?php

namespace App\Modules\Sources\Tests\Unit;

use App\Modules\Sources\Services\EventContentHasher;
use PHPUnit\Framework\TestCase;

class EventContentHasherTest extends TestCase
{
    public function test_hash_has_64_hexadecimal_characters(): void
    {
        $hasher = new EventContentHasher;

        $hash = $hasher->hash(['source' => 'GITLAB']);

        $this->assertMatchesRegularExpression('/^[a-f0-9]{64}$/', $hash);
    }

    public function test_same_content_produces_same_hash(): void
    {
        $hasher = new EventContentHasher;

        $first = ['source' => 'GITLAB', 'severity' => 'HIGH'];
        $second = ['severity' => 'HIGH', 'source' => 'GITLAB'];

        $this->assertSame($hasher->hash($first), $hasher->hash($second));
    }

    public function test_different_content_produces_different_hash(): void
    {
        $hasher = new EventContentHasher;

        $first = ['severity' => 'HIGH'];
        $second = ['severity' => 'CRITICAL'];

        $this->assertNotSame($hasher->hash($first), $hasher->hash($second));
    }

    public function test_nested_object_keys_are_normalized(): void
    {
        $hasher = new EventContentHasher;

        $first = ['payload' => (object) ['a' => 1, 'b' => 2]];
        $second = ['payload' => (object) ['b' => 2, 'a' => 1]];

        $this->assertSame($hasher->hash($first), $hasher->hash($second));
    }

    public function test_array_order_is_preserved(): void
    {
        $hasher = new EventContentHasher;

        $first = ['payload' => [1, 2, 3]];
        $second = ['payload' => [3, 2, 1]];

        $this->assertNotSame($hasher->hash($first), $hasher->hash($second));
    }

    public function test_empty_object_and_empty_array_are_different(): void
    {
        $hasher = new EventContentHasher;

        $first = ['payload' => (object) []];
        $second = ['payload' => []];

        $this->assertNotSame($hasher->hash($first), $hasher->hash($second));
    }
}
