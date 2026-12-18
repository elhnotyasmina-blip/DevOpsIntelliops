<?php

namespace App\Shared\Metrics;

/**
 * Mise en forme des mesures au format texte de Prometheus (version 0.0.4).
 *
 *     # HELP intelliops_users Comptes utilisateurs par statut.
 *     # TYPE intelliops_users gauge
 *     intelliops_users{status="ACTIVE"} 12
 */
final class PrometheusTextFormat
{
    public const CONTENT_TYPE = 'text/plain; version=0.0.4; charset=utf-8';

    /**
     * @param  list<Metric>  $metrics
     */
    public static function render(array $metrics): string
    {
        $lines = [];

        foreach ($metrics as $metric) {
            $lines[] = "# HELP {$metric->name} ".self::escapeHelp($metric->help);
            $lines[] = "# TYPE {$metric->name} {$metric->type}";

            foreach ($metric->samples() as $sample) {
                $lines[] = $metric->name.$sample['suffix'].self::labels($sample['labels']).' '.self::value($sample['value']);
            }
        }

        return $lines === [] ? '' : implode("\n", $lines)."\n";
    }

    /**
     * @param  array<string, string>  $labels
     */
    private static function labels(array $labels): string
    {
        if ($labels === []) {
            return '';
        }

        $pairs = [];
        foreach ($labels as $name => $value) {
            $pairs[] = $name.'="'.str_replace(['\\', '"', "\n"], ['\\\\', '\\"', '\\n'], $value).'"';
        }

        return '{'.implode(',', $pairs).'}';
    }

    private static function escapeHelp(string $help): string
    {
        return str_replace(['\\', "\n"], ['\\\\', '\\n'], $help);
    }

    private static function value(float $value): string
    {
        if (is_nan($value)) {
            return 'NaN';
        }

        if (is_infinite($value)) {
            return $value > 0 ? '+Inf' : '-Inf';
        }

        return floor($value) === $value && abs($value) < 1e15
            ? number_format($value, 0, '.', '')
            : (string) $value;
    }
}
