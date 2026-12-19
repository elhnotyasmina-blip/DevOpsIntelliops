<?php

namespace App\Modules\Notifications\Contracts;

use DateTimeInterface;

/**
 * Un envoi d'une notification, vu par un autre module (par exemple la chronologie d'un
 * incident) : canal, resultat et dates. Jamais le destinataire ni le message.
 */
final readonly class NotificationDelivery
{
    public function __construct(
        public string $channel,
        public string $status,
        public int $attempts,
        public ?DateTimeInterface $sentAt,
        public DateTimeInterface $recordedAt,
    ) {}
}
