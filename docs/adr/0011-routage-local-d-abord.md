# ADR 0011 — Routage des modèles : le local d'abord, la frontière sur incident mesuré

Date : 2026-12-13 · Statut : proposée

## Contexte
En V5, `02_Factory/config.json` faisait monter vers un modèle plus puissant sur refus (`escalateOn` contient « refus »). Le correctif qui distinguait incident technique et refus de sécurité est resté sur une branche. Escalader sur refus revient à chercher le modèle qui acceptera ce qu'un autre a refusé.
En V6, `orchestration/scheduler.py` (W08-M02) trie les moteurs par quota journalier restant : les moteurs distants à quota passent d'abord, le moteur `local` (sans quota) passe en dernier, sauf s'il est seul possible. C'est l'inverse de « local d'abord ».

## Décision
- Trois paliers : **local** (machine du propriétaire), **distant gratuit** (quotas de `orchestration/engines_w08.json`), **frontière**.
- Le local est le palier par défaut de toute tâche.
- On monte d'un palier seulement sur incident technique mesuré :
  - délai dépassé ;
  - moteur indisponible ;
  - boucle détectée par le coupe-circuit de l'ADR 0009 ;
  - preuve rouge rejouée selon l'ADR 0012.
  L'incident est enregistré avec sa mesure ; sans mesure, pas d'escalade.
- On ne monte jamais de palier sur un refus. Sur un refus d'un fournisseur, on change de fournisseur au même palier, comme le veut l'artefact d'Amadeus « Fuck Anthropic » (7 décembre 2026) : le modèle est une pièce remplaçable. Le refus est inscrit au journal des décisions avec le fournisseur qui a refusé. S'il ne reste aucun autre fournisseur au même palier, la tâche s'arrête et entre dans la liste groupée (ADR 0008).
- Amendement du 16 décembre 2026 : appliqué par NEO-R04 (ADR 0033), à la demande d'Amadeus.
- Les données privées du patrimoine ne quittent pas le palier local, quel que soit l'incident. Une tâche qui en contient ne monte pas : elle attend ou échoue.
- `scheduler.py` est corrigé : le local passe en premier tant qu'il a du temps disponible dans l'horizon. Un test de `orchestration/tests/` vérifie qu'une tâche possible en local y est placée.

## Conséquences
- La frontière ne sert que là où le local a échoué de façon mesurée : son coût devient lisible incident par incident.
- Un refus devient une donnée visible au journal ; il change le fournisseur, jamais le palier.
- La définition de « preuve rouge » dépend de l'ADR 0012 ; ce routage s'applique une fois la chaîne de verdict en place.
