<?php

namespace App\Modules\Incidents\Enums;

enum IncidentStatus: string
{
    case Open = 'OPEN';
    case Acknowledged = 'ACKNOWLEDGED';
    case Resolved = 'RESOLVED';
    case Closed = 'CLOSED';
}
