<?php

/*
 * Regles fixes du module Incidents. Volontairement dans le code et non dans l'ecran
 * "Parametres" ni dans le .env : elles se changent par une merge request relue.
 */
return [

    // Une demande d'approbation sans reponse humaine expire apres ce delai :
    // l'action sensible n'est alors pas executee (decision d'equipe du 4 decembre 2026).
    'approval_ttl_minutes' => 30,

];
