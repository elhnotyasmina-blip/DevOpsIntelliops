<?php

namespace App\Modules\Users\Enums;

enum UserStatus: string
{
    case Pending = 'PENDING';
    case Active = 'ACTIVE';
    case Inactive = 'INACTIVE';
}
