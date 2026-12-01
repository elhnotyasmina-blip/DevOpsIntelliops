<?php

namespace App\Shared\Audit;

/**
 * Probleme detecte par audit.verify_chain() sur une ligne du journal.
 */
enum AuditChainProblem: string
{
    /** Le contenu de la ligne a change apres son ecriture */
    case ContentModified = 'CONTENT_MODIFIED';

    /** La ligne precedente a ete supprimee ou remplacee */
    case ChainBroken = 'CHAIN_BROKEN';

    /**
     * Texte renvoye par audit.verify_chain() (infra/postgres/init/02-audit.sql).
     */
    public static function fromDatabase(string $problem): self
    {
        return $problem === 'contenu modifie' ? self::ContentModified : self::ChainBroken;
    }

    public function label(): string
    {
        return match ($this) {
            self::ContentModified => 'contenu modifie',
            self::ChainBroken => 'chainage rompu',
        };
    }
}
