<?php

namespace App\Shared\Audit;

enum ActorType: string
{
    case User = 'user';
    case Agent = 'agent';
    case System = 'system';
}
