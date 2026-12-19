<?php

namespace Database\Seeders;

use App\Modules\Incidents\Contracts\Enums\IncidentType;
use App\Modules\Incidents\Enums\IncidentStatus;
use App\Modules\Incidents\Models\Incident;
use App\Modules\Notifications\Enums\Channel;
use App\Modules\Notifications\Enums\NotificationStatus;
use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Users\Enums\Role;
use App\Modules\Users\Models\User;
use App\Shared\Enums\Environment;
use App\Shared\Enums\Severity;
use Illuminate\Database\Seeder;
use RuntimeException;

/**
 * Donnees fictives pour la page Notifications, en attendant l'agent 3.
 * Jamais lance automatiquement : php artisan db:seed --class=DemoNotificationsSeeder
 *
 * Idempotent : relance sans doublon. Comptes : security@ et backend@intelliops.local (UsersSeeder).
 */
class DemoNotificationsSeeder extends Seeder
{
    public function run(): void
    {
        if (app()->isProduction()) {
            throw new RuntimeException('Donnees de demonstration interdites en production.');
        }

        $security = $this->incident('[DEMO] Faille critique dans une dependance', IncidentType::Vulnerability, Severity::Critical);
        $backend = $this->incident('[DEMO] Le backend redemarre en boucle', IncidentType::Backend, Severity::High);
        $slow = $this->incident('[DEMO] Temps de reponse eleve', IncidentType::Backend, Severity::Medium);

        // Deux canaux pour la meme alerte, non lue
        $this->alert(1, $security, Role::Security, [
            [Channel::Dashboard, NotificationStatus::Sent],
            [Channel::Email, NotificationStatus::Sent],
        ]);
        // Canal prevu en echec, envoyee par le canal de secours
        $this->alert(2, $security, Role::Security, [[Channel::Teams, NotificationStatus::FallbackSent]]);
        // Email en echec apres 3 essais
        $this->alert(3, $backend, Role::Backend, [
            [Channel::Dashboard, NotificationStatus::Sent],
            [Channel::Email, NotificationStatus::Failed],
        ]);
        // Deja lue
        $this->alert(4, $slow, Role::Backend, [[Channel::Dashboard, NotificationStatus::Sent]], read: true);
    }

    private function incident(string $title, IncidentType $type, Severity $severity): Incident
    {
        return Incident::firstOrCreate(['title' => $title], [
            'type' => $type,
            'severity' => $severity,
            'status' => IncidentStatus::Open,
            'component' => 'backend',
            'environment' => Environment::Production,
            'first_seen_at' => now()->subHour(),
            'last_seen_at' => now(),
        ]);
    }

    /**
     * @param  list<array{Channel, NotificationStatus}>  $deliveries
     */
    private function alert(int $number, Incident $incident, Role $role, array $deliveries, bool $read = false): void
    {
        $user = User::query()->where('email', strtolower($role->value).'@intelliops.local')->firstOrFail();

        foreach ($deliveries as [$channel, $status]) {
            $failed = $status === NotificationStatus::Failed;

            NotificationLog::firstOrCreate(
                [
                    'alert_id' => sprintf('00000000-0000-4000-8000-%012d', $number),
                    'user_id' => $user->id,
                    'channel' => $channel,
                ],
                [
                    'incident_id' => $incident->id,
                    'incident_type' => $incident->type,
                    'severity' => $incident->severity,
                    'recipient' => $channel === Channel::Teams ? 'Equipe '.$role->value : $user->email,
                    'subject' => "[{$incident->severity->value}] {$incident->title}",
                    'message' => "Incident : {$incident->title}. Composant : {$incident->component}.",
                    'status' => $status,
                    'attempts' => $failed ? 3 : 1,
                    'error' => $failed ? 'SMTP: connection timed out' : null,
                    'sent_at' => $failed ? null : now(),
                    'read_at' => $read ? now() : null,
                ],
            );
        }
    }
}
