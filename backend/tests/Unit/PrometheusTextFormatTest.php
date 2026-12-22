<?php

namespace Tests\Unit;

use App\Shared\Metrics\Metric;
use App\Shared\Metrics\PrometheusTextFormat;
use InvalidArgumentException;
use PHPUnit\Framework\TestCase;

class PrometheusTextFormatTest extends TestCase
{
    public function test_renders_help_type_and_samples(): void
    {
        $metric = Metric::gauge('intelliops_demo', 'Demo.', ['status'])
            ->fill(['status' => ['A', 'B']])
            ->set(['status' => 'B'], 3);

        $this->assertSame(
            "# HELP intelliops_demo Demo.\n# TYPE intelliops_demo gauge\nintelliops_demo{status=\"A\"} 0\nintelliops_demo{status=\"B\"} 3\n",
            PrometheusTextFormat::render([$metric]),
        );
    }

    public function test_escapes_label_values_and_help(): void
    {
        $metric = Metric::gauge('intelliops_demo', "Ligne 1\nligne 2 \\", ['status'])
            ->set(['status' => "a\"b\\c\nd"], 1.5);

        $this->assertSame(
            "# HELP intelliops_demo Ligne 1\\nligne 2 \\\\\n# TYPE intelliops_demo gauge\nintelliops_demo{status=\"a\\\"b\\\\c\\nd\"} 1.5\n",
            PrometheusTextFormat::render([$metric]),
        );
    }

    public function test_labels_are_ordered_as_declared(): void
    {
        $metric = Metric::gauge('intelliops_demo', 'Demo.', ['a', 'b'])->set(['b' => '2', 'a' => '1'], 1);

        $this->assertStringContainsString('intelliops_demo{a="1",b="2"} 1', PrometheusTextFormat::render([$metric]));
    }

    public function test_rejects_invalid_names_and_wrong_labels(): void
    {
        foreach (['1abc', 'intelliops-demo', 'a b'] as $name) {
            try {
                Metric::gauge($name, 'Demo.');
                $this->fail("Nom accepte : {$name}");
            } catch (InvalidArgumentException) {
                $this->addToAssertionCount(1);
            }
        }

        $this->expectException(InvalidArgumentException::class);
        Metric::gauge('intelliops_demo', 'Demo.', ['status'])->set(['email' => 'x'], 1);
    }

    public function test_renders_counters_and_histograms(): void
    {
        $counter = Metric::counter('intelliops_demo_total', 'Demo.', ['route'])->set(['route' => 'a.b'], 7);
        $histogram = Metric::histogram('intelliops_demo_seconds', 'Demo.', ['route'])
            ->setHistogram(['route' => 'a.b'], ['0.1' => 1, '1' => 2], 1.5, 3);

        $this->assertSame(
            "# HELP intelliops_demo_total Demo.\n# TYPE intelliops_demo_total counter\nintelliops_demo_total{route=\"a.b\"} 7\n"
            ."# HELP intelliops_demo_seconds Demo.\n# TYPE intelliops_demo_seconds histogram\n"
            ."intelliops_demo_seconds_bucket{route=\"a.b\",le=\"0.1\"} 1\n"
            ."intelliops_demo_seconds_bucket{route=\"a.b\",le=\"1\"} 2\n"
            ."intelliops_demo_seconds_bucket{route=\"a.b\",le=\"+Inf\"} 3\n"
            ."intelliops_demo_seconds_sum{route=\"a.b\"} 1.5\n"
            ."intelliops_demo_seconds_count{route=\"a.b\"} 3\n",
            PrometheusTextFormat::render([$counter, $histogram]),
        );
    }

    public function test_histograms_reserve_the_le_label_and_have_no_plain_value(): void
    {
        try {
            Metric::histogram('intelliops_demo_seconds', 'Demo.', ['le']);
            $this->fail('Etiquette le acceptee');
        } catch (InvalidArgumentException) {
            $this->addToAssertionCount(1);
        }

        $this->expectException(InvalidArgumentException::class);
        Metric::histogram('intelliops_demo_seconds', 'Demo.')->set([], 1);
    }

    public function test_rejects_reserved_label_names(): void
    {
        $this->expectException(InvalidArgumentException::class);
        Metric::gauge('intelliops_demo', 'Demo.', ['__name__']);
    }
}
