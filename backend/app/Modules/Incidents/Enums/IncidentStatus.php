<?php

namespace App\Modules\Incidents\Enums;

enum IncidentStatus: string
{
    case Open = 'open';
    case Acknowledged = 'acknowledged';
    case Resolved = 'resolved';
    case Closed = 'closed';
}
