<?php

namespace App\Shared\Metrics;

use Illuminate\Contracts\Container\Container;
use Illuminate\Support\Facades\Log;
use InvalidArgumentException;
use Throwable;

/**
 * Liste des fournisseurs de mesures (modules, requetes HTTP), et lecture de toutes les mesures.
 *
 * Un fournisseur en erreur (base indisponible, bug) ne bloque pas les autres : ses mesures
 * sont absentes et intelliops_metrics_collector_success{collector="..."} vaut 0 (alerte
 * MetricsCollectorFailing). Le detail de l'erreur va dans les logs, jamais dans la reponse.
 */
final class MetricsRegistry
{
    /** @var array<string, class-string<MetricsCollector>> */
    private array $collectors = [];

    public function __construct(private readonly Container $container) {}

    /**
     * @param  class-string<MetricsCollector>  $collector
     */
    public function register(string $collector): void
    {
        if (! is_subclass_of($collector, MetricsCollector::class)) {
            throw new InvalidArgumentException("{$collector} n'implemente pas ".MetricsCollector::class);
        }

        $this->collectors[$collector] = $collector;
    }

    /**
     * @return list<Metric>
     */
    public function collect(): array
    {
        $metrics = [];
        $success = Metric::gauge(
            'intelliops_metrics_collector_success',
            'Lecture des mesures reussie (1) ou en erreur (0), par fournisseur.',
            ['collector'],
        );

        foreach ($this->collectors as $class) {
            /** @var MetricsCollector $collector */
            $collector = $this->container->make($class);

            try {
                $collected = $collector->collect();
            } catch (Throwable $e) {
                Log::warning('Mesures metier : lecture impossible', [
                    'collector' => $collector->name(),
                    'exception' => $e::class,
                ]);
                $success->set(['collector' => $collector->name()], 0);

                continue;
            }

            array_push($metrics, ...$collected);
            $success->set(['collector' => $collector->name()], 1);
        }

        $metrics[] = $success;

        return $metrics;
    }
}
