<?php

namespace App\Modules\Notifications\Contracts;

/**
 * Envois de notifications d'un incident, pour sa chronologie, sans acceder au modele
 * NotificationLog (frontiere Deptrac).
 */
interface IncidentNotificationHistory
{
    /**
     * Tous les envois de l'incident, du plus ancien au plus recent.
     *
     * @return list<NotificationDelivery>
     */
    public function deliveries(int $incidentId): array;
}
