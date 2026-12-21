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

## Amendement proposé — Ambition-First (20 décembre 2026)
La règle de local par défaut et d'incident préalable est remplacée, pour les données autorisées, par une sélection initiale selon le résultat attendu, la qualité, les capacités, la latence totale et le budget autorisé. Le local est préféré à résultat équivalent ; aucun échec préalable n'est exigé pour choisir un moteur autorisé plus adapté. Les données privées restent locales. Aucun coût supplémentaire sans autorisation. Un refus de sécurité, de permission ou de confidentialité arrête l'action concernée : aucun changement de fournisseur pour contourner ce refus. Un incident purement technique autorise un reroutage tracé. ADR 0021 fixe le périmètre ; le routeur optimise les moyens. Les règles historiques ci-dessus restent conservées pour provenance, mais les dispositions incompatibles sont remplacées si cet amendement est adopté.
Critères d'acceptation : choix initial distant autorisé lorsque le local ne satisfait pas la qualité requise ; préférence locale à qualité équivalente ; refus de fuite privée, de dépense non autorisée et de contournement de sécurité. Implémentation scheduler et policy à tester avant activation.
