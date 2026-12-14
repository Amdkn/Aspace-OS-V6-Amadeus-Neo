# ADR 0028 — Un journal V6 en ajout seul, chaîné et vérifié par la CI

Date : 2026-12-14 · Statut : Proposée

## Contexte
L'extraction YouTube du 14 décembre 2026 (967 vidéos) revient sur une même leçon d'architecture d'agents : ne jamais modifier en place, tout écrire dans un journal d'événements en ajout seul, et garder un module d'invariants séparé du producteur. V6 a déjà cette règle dans Supabase pour les missions (`aspace_v6.mission_event` et `mission_receipt`, protégés par `aspace_v6.append_only()`), mais pas pour les décisions, les GO d'Amadeus et les ADR. Or l'ADR 0016 place la vérité dans Git, et Supabase doit pouvoir se reconstruire depuis le dépôt.

## Décision
1. `journal/events/AAAA-MM.jsonl` est le journal durable de V6 dans Git : une ligne JSON canonique par événement (`seq`, `ts`, `actor`, `kind`, `subject`, `payload`, `prev`, `hash`), chaque empreinte couvrant la précédente.
2. On n'écrit qu'avec `journal/ledger.py append`. On ne corrige jamais une ligne : on ajoute un événement `correction` qui cite l'empreinte corrigée.
3. Règles bloquantes, appliquées par la CI « Journal append-only » sur chaque PR :
   - chaîne intacte, numérotation continue, horodatage croissant, fichier du bon mois ;
   - rien de ce qui existe sur la branche de base n'est modifié ni supprimé ;
   - acteur connu et type connu (toute action est attribuable) ;
   - aucune donnée interdite dans un dépôt public : jeton, clé, JWT, clé privée, adresse électronique, lien d'historique YouTube (ADR 0006, 0016, 0025).
4. Les invariants du L0 (ADR 0019) ne sont pas ratifiés : leurs contrôles (décision sans source, GO sans citation, mission sans point de reprise) sont signalés sans bloquer, comme l'ADR 0019 le prévoit. Ils deviendront bloquants le jour où Amadeus ratifie.
5. Le journal Git et les tables d'événements Supabase se complètent : Git porte les décisions et les GO, Supabase porte l'exécution des missions. Une projection ultérieure pourra rejouer le journal dans Supabase (ADR 0016).

## Conséquences
- Un agent qui réécrit l'histoire fait échouer la CI ; l'autopilote ne fusionne pas une PR rouge.
- Les GO d'Amadeus ont un lieu durable et citable, ce qui prépare la porte GO de l'ADR 0030.
- Limite : le journal ne prouve pas l'identité de l'auteur d'une ligne, puisque tous les agents écrivent aujourd'hui avec le même compte GitHub. L'ADR 0017 (une identité par écrivain) reste la vraie réponse.
