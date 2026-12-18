<?php

namespace App\Modules\Notifications\Services;

use App\Modules\Notifications\Models\NotificationLog;
use App\Modules\Users\Contracts\HasRole;
use Illuminate\Contracts\Pagination\LengthAwarePaginator;
use Illuminate\Database\Eloquent\Builder;
use Illuminate\Database\Query\Builder as QueryBuilder;

/**
 * Page Notifications : une ligne par alerte et par destinataire, quel que soit le nombre de canaux.
 */
class NotificationInbox
{
    /**
     * @param  array<string, mixed>  $filters
     * @return LengthAwarePaginator<int, NotificationGroup>
     */
    public function paginate(HasRole $user, array $filters): LengthAwarePaginator
    {
        $query = NotificationLog::query()->visibleTo($user)->firstOfAlert();

        if (isset($filters['search'])) {
            $search = '%'.addcslashes(trim((string) $filters['search']), '\\%_').'%';

            $query->where(function (Builder $query) use ($search): void {
                $query->where('subject', 'ilike', $search)
                    ->orWhere('message', 'ilike', $search);
            });
        }

        if (isset($filters['unread'])) {
            $query->whereNull('read_at', not: ! filter_var($filters['unread'], FILTER_VALIDATE_BOOLEAN));
        }

        if (isset($filters['has_approval'])) {
            $query->whereNull('approval_id', not: filter_var($filters['has_approval'], FILTER_VALIDATE_BOOLEAN));
        }

        foreach (['severity', 'incident_type'] as $column) {
            if (isset($filters[$column])) {
                $query->where($column, $filters[$column]);
            }
        }

        $this->filterByDelivery($query, array_intersect_key($filters, ['channel' => true, 'status' => true]));

        $page = $query
            ->orderByDesc('created_at')
            ->orderByDesc('id')
            ->paginate((int) ($filters['per_page'] ?? 25))
            ->appends($filters);

        // Tous les envois de la page en une seule requete, puis ranges par alerte ET destinataire :
        // une meme alerte est envoyee a plusieurs personnes
        $deliveries = NotificationLog::query()
            ->visibleTo($user)
            ->whereIn('alert_id', $page->getCollection()->pluck('alert_id')->unique())
            ->orderBy('id')
            ->get()
            ->groupBy(fn (NotificationLog $log): string => $this->groupKey($log));

        return $page->through(fn (NotificationLog $log): NotificationGroup => new NotificationGroup(
            $log,
            $deliveries->get($this->groupKey($log), collect([$log])),
        ));
    }

    public function find(NotificationLog $log): NotificationGroup
    {
        $deliveries = NotificationLog::query()->sameAlertAs($log)->orderBy('id')->get();

        return new NotificationGroup($deliveries->first() ?? $log, $deliveries);
    }

    /**
     * Alertes non lues dont l'utilisateur est le destinataire (donc 0 pour un administrateur).
     */
    public function unreadCount(HasRole $user): int
    {
        return NotificationLog::query()
            ->where('user_id', $user->getId())
            ->firstOfAlert()
            ->whereNull('read_at')
            ->count();
    }

    /**
     * Marque toute l'alerte : l'avoir lue sur un canal suffit. La premiere date de lecture est gardee.
     */
    public function markAsRead(NotificationLog $log): void
    {
        NotificationLog::query()
            ->sameAlertAs($log)
            ->whereNull('read_at')
            ->update(['read_at' => now()]);
    }

    public function markAllAsRead(HasRole $user): void
    {
        NotificationLog::query()
            ->where('user_id', $user->getId())
            ->whereNull('read_at')
            ->update(['read_at' => now()]);
    }

    /**
     * Canal et resultat : un des envois de l'alerte doit correspondre (pas forcement le premier).
     *
     * @param  Builder<NotificationLog>  $query
     * @param  array<string, mixed>  $conditions
     */
    private function filterByDelivery(Builder $query, array $conditions): void
    {
        if ($conditions === []) {
            return;
        }

        $query->whereExists(function (QueryBuilder $delivery) use ($conditions): void {
            $delivery->from('notification_logs as delivery')
                ->whereColumn('delivery.alert_id', 'notification_logs.alert_id')
                ->whereRaw('delivery.user_id IS NOT DISTINCT FROM notification_logs.user_id');

            foreach ($conditions as $column => $value) {
                $delivery->where('delivery.'.$column, $value);
            }
        });
    }

    private function groupKey(NotificationLog $log): string
    {
        return $log->alert_id.'|'.$log->user_id;
    }
}
