<?php

namespace App\Modules\Sources\Enums;

/**
 * Outils dont la plateforme collecte les evenements.
 */
enum SourceType: string
{
    case Gitlab = 'GITLAB';
    case Jenkins = 'JENKINS';
    case Sonarqube = 'SONARQUBE';
    case Trivy = 'TRIVY';
    case Zap = 'ZAP';
    case Docker = 'DOCKER';
    case Kubernetes = 'KUBERNETES';
    case Prometheus = 'PROMETHEUS';
    case LinuxLogs = 'LINUX_LOGS';
}
