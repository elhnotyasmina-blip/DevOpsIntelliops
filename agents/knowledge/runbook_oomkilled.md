# Runbook : conteneur OOMKilled
Symptome : redemarrages en boucle, code de sortie 137.
Cause probable : limite memoire trop basse ou fuite memoire.
Actions : verifier `docker inspect`, augmenter la limite memoire, analyser les logs applicatifs.
Action sensible (validation humaine requise) : redemarrer le service de base de donnees.
