<?php

namespace App\Modules\Notifications\Enums;

enum NotificationStatus: string
{
    case Pending = 'PENDING';
    case Sent = 'SENT';
    case Failed = 'FAILED';
}
