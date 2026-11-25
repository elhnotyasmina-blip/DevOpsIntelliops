<?php

namespace App\Modules\Sources\Enums;

/**
 * Nature du signal technique (champ event_type du contrat d'echange).
 */
enum EventType: string
{
    case PipelineFailure = 'PIPELINE_FAILURE';
    case Vulnerability = 'VULNERABILITY';
    case QualityIssue = 'QUALITY_ISSUE';
    case ContainerFailure = 'CONTAINER_FAILURE';
    case MetricAlert = 'METRIC_ALERT';
    case Log = 'LOG';
}
