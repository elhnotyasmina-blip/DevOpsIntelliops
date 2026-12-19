# ADR 0006 : Empreinte des événements

- Statut : accepté
- Date : 2026-12-06
- Auteur : Aya El Jebari (Agent 2)

## Contexte
L'Agent 2 doit reconnaître qu'un événement décrit le même problème qu'un autre,
malgré les valeurs qui changent à chaque fois (numéros, IP, dates, identifiants).

## Décision
- Gabarit par regex : valeurs significatives gardées (CVE, exit code, code HTTP),
  valeurs variables remplacées par <UUID>, <DATE>, <IP>, <ID>, <NUM>, dans cet ordre.
- Empreinte = SHA-256 de source, environnement, type, composant et gabarit
  (64 caractères hexadécimaux, comme la colonne fingerprint du backend).
- Les regex sont du code testé, pas une configuration : les modifier change
  toutes les empreintes et casse la corrélation des incidents ouverts.

## Alternative écartée : Drain3
Le rapport prévoyait Drain3. Écarté pour l'empreinte après un essai (Drain3 0.9.11) :
- le gabarit change avec le temps (même message, empreinte différente) ;
- « exit code 1 » et « exit code 2 » finissent dans le même groupe ;
- l'apprentissage est en mémoire : avec plusieurs workers, il faudrait un état
  partagé avec des verrous.
Drain3 reste envisageable pour explorer les familles de logs, pas pour identifier.

## Évaluation
tests/analysis/donnees/paires_empreinte.yaml : 16/16 paires annotées correctes,
1 limite connue (même problème formulé autrement), laissée à la couche RAG + LLM.