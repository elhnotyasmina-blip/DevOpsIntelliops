<?php

namespace App\Modules\Notifications\Services;

use App\Modules\Notifications\Models\NotificationLog;
use Illuminate\Support\Collection;

/**
 * Une alerte recue par une personne : le premier envoi (contenu, lecture) et tous les envois,
 * un par canal.
 */
final readonly class NotificationGroup
{
    /**
     * @param  Collection<int, NotificationLog>  $deliveries
     */
    public function __construct(
        public NotificationLog $notification,
        public Collection $deliveries,
    ) {}
}
