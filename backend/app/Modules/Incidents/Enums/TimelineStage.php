<?php

namespace App\Modules\Incidents\Enums;

/**
 * Les 6 etapes de la chronologie d'un incident, toujours dans cet ordre.
 */
enum TimelineStage: string
{
    // Le premier evenement est collecte a sa source par l'agent 1
    case EventReceived = 'EVENT_RECEIVED';
    // L'agent 1 a normalise l'evenement et l'a depose dans le backend
    case Extraction = 'EXTRACTION';
    // L'agent 2 a analyse l'incident (regles ou LLM + RAG)
    case Analysis = 'ANALYSIS';
    // Une action sensible attend, ou a recu, la decision d'un humain
    case HumanApproval = 'HUMAN_APPROVAL';
    // L'agent 3 a prevenu les personnes concernees
    case Notification = 'NOTIFICATION';
    // Un humain prend en charge, resout et clot l'incident
    case HumanHandling = 'HUMAN_HANDLING';
}
