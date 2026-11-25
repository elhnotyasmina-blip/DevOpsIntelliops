<?php

namespace App\Modules\Incidents\Enums;

/**
 * Qui a produit l'analyse : une regle deterministe ou le LLM (avec RAG).
 */
enum AnalysisMethod: string
{
    case Rule = 'rule';
    case Llm = 'llm';
}
