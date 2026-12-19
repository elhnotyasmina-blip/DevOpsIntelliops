<?php

namespace App\Shared\Metrics;

use InvalidArgumentException;

/**
 * Une mesure exposee a Prometheus : jauge, compteur ou histogramme.
 *
 *     Metric::gauge('intelliops_users', 'Comptes utilisateurs par statut.', ['status'])
 *         ->set(['status' => 'ACTIVE'], 12);
 *
 * - gauge     : une valeur lue a l'instant T (peut monter et descendre) ;
 * - counter   : un total qui ne fait qu'augmenter (remis a 0 au redemarrage, Prometheus le gere) ;
 * - histogram : des durees rangees par paliers (_bucket{le="..."}, _sum, _count).
 *
 * Regles (docs/architecture/monitoring.md) :
 *  - les etiquettes (labels) prennent un petit nombre de valeurs FIXES (enums, noms de routes) :
 *    jamais d'identifiant, d'e-mail, d'IP ni de texte libre (donnees personnelles, explosion
 *    du nombre de series dans Prometheus) ;
 *  - une valeur par combinaison d'etiquettes : set() remplace la valeur precedente.
 */
final class Metric
{
    private const NAME = '/^[a-zA-Z_:][a-zA-Z0-9_:]*$/';

    private const LABEL = '/^[a-zA-Z_][a-zA-Z0-9_]*$/';

    /** @var array<string, array{suffix: string, labels: array<string, string>, value: float}> */
    private array $samples = [];

    /**
     * @param  list<string>  $labelNames
     */
    private function __construct(
        public readonly string $name,
        public readonly string $help,
        public readonly string $type,
        public readonly array $labelNames,
    ) {}

    /**
     * @param  list<string>  $labelNames
     */
    public static function gauge(string $name, string $help, array $labelNames = []): self
    {
        return self::make($name, $help, 'gauge', $labelNames);
    }

    /**
     * @param  list<string>  $labelNames
     */
    public static function counter(string $name, string $help, array $labelNames = []): self
    {
        return self::make($name, $help, 'counter', $labelNames);
    }

    /**
     * @param  list<string>  $labelNames  sans "le" (reserve aux paliers)
     */
    public static function histogram(string $name, string $help, array $labelNames = []): self
    {
        if (in_array('le', $labelNames, true)) {
            throw new InvalidArgumentException("Etiquette \"le\" reservee aux paliers de l'histogramme {$name}");
        }

        return self::make($name, $help, 'histogram', $labelNames);
    }

    /**
     * @param  list<string>  $labelNames
     */
    private static function make(string $name, string $help, string $type, array $labelNames): self
    {
        if (preg_match(self::NAME, $name) !== 1) {
            throw new InvalidArgumentException("Nom de mesure invalide : {$name}");
        }

        foreach ($labelNames as $label) {
            if (preg_match(self::LABEL, $label) !== 1 || str_starts_with($label, '__')) {
                throw new InvalidArgumentException("Nom d'etiquette invalide : {$label}");
            }
        }

        return new self($name, $help, $type, $labelNames);
    }

    /**
     * Valeur d'une jauge ou d'un compteur.
     *
     * @param  array<string, string>  $labels  exactement les etiquettes declarees
     */
    public function set(array $labels, int|float $value): self
    {
        if ($this->type === 'histogram') {
            throw new InvalidArgumentException("{$this->name} est un histogramme : utiliser setHistogram()");
        }

        return $this->sample('', $this->ordered($labels), $value);
    }

    /**
     * Valeurs d'un histogramme pour une combinaison d'etiquettes.
     *
     * @param  array<string, string>  $labels  exactement les etiquettes declarees
     * @param  array<string, int>  $buckets  palier ("0.05", "1"...) => nombre CUMULE d'observations <= palier
     * @param  float  $sum  somme des observations
     * @param  int  $count  nombre total d'observations (= palier "+Inf")
     */
    public function setHistogram(array $labels, array $buckets, float $sum, int $count): self
    {
        if ($this->type !== 'histogram') {
            throw new InvalidArgumentException("{$this->name} n'est pas un histogramme");
        }

        $labels = $this->ordered($labels);

        foreach ($buckets as $le => $cumulative) {
            $this->sample('_bucket', [...$labels, 'le' => (string) $le], $cumulative);
        }

        $this->sample('_bucket', [...$labels, 'le' => '+Inf'], $count);
        $this->sample('_sum', $labels, $sum);

        return $this->sample('_count', $labels, $count);
    }

    /**
     * Met a $value chaque combinaison des valeurs possibles (souvent 0), pour que Prometheus
     * voie une serie a 0 plutot qu'une serie absente (les alertes "> 0" restent evaluables).
     *
     * @param  array<string, list<string>>  $values  etiquette => valeurs possibles
     */
    public function fill(array $values, int|float $value = 0): self
    {
        $combinations = [[]];
        foreach ($this->labelNames as $label) {
            $next = [];
            foreach ($combinations as $combination) {
                foreach ($values[$label] ?? [] as $labelValue) {
                    $next[] = [...$combination, $label => $labelValue];
                }
            }
            $combinations = $next;
        }

        foreach ($combinations as $combination) {
            $this->set($combination, $value);
        }

        return $this;
    }

    /**
     * @return list<array{suffix: string, labels: array<string, string>, value: float}>
     */
    public function samples(): array
    {
        return array_values($this->samples);
    }

    /**
     * @param  array<string, string>  $labels
     * @return array<string, string>
     */
    private function ordered(array $labels): array
    {
        $names = array_keys($labels);
        sort($names);
        $expected = $this->labelNames;
        sort($expected);

        if ($names !== $expected) {
            throw new InvalidArgumentException("Etiquettes de {$this->name} : attendu [".implode(', ', $this->labelNames).']');
        }

        $ordered = [];
        foreach ($this->labelNames as $label) {
            $ordered[$label] = $labels[$label];
        }

        return $ordered;
    }

    /**
     * @param  array<string, string>  $labels
     */
    private function sample(string $suffix, array $labels, int|float $value): self
    {
        $this->samples[$suffix.serialize($labels)] = ['suffix' => $suffix, 'labels' => $labels, 'value' => (float) $value];

        return $this;
    }
}
