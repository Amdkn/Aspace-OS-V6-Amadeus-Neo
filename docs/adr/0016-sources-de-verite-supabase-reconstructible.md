# ADR 0016 — Hiérarchie des sources de vérité ; Supabase reconstructible depuis le dépôt

Date : 2026-12-13 · Statut : proposée · Amende : ADR 0001, 0002

## Contexte
Trois documents désignent trois sources de vérité différentes : le Drive (ADR 0001), Supabase (« Supabase First » dans le registre) et Git (principe de mémoire en formats ouverts). Aucune hiérarchie n'est écrite. Deux copies éditées en parallèle divergent en silence.
Le dépôt ne permet pas non plus de reconstruire la production :
- `supabase/migrations/` ne contient que trois migrations ;
- l'en-tête de `20261212040000_workgraph_v2.sql` le dit « NON APPLIQUÉ en production » ;
- les fonctions et tâches de `supabase/workgraph/*.sql` (autoclose, outbox, projection, secrets partagés) sont hors migrations.
En V5, le planificateur gardait son état en mémoire, et un redémarrage le perdait.

## Décision
| Ce qui fait foi | Source de vérité | Copies autorisées |
| --- | --- | --- |
| Technique : code, schéma SQL, workflows, ADR, données de test synthétiques | Dépôt Git public | Aucune copie éditable |
| Patrimoine : exports, transcriptions, décisions privées, inventaires | Registre Git privé, local au poste | Aucune hors du poste |
| État opérationnel : missions, états, reçus, événements, observations | Supabase, reconstructible | Export quotidien vers le registre privé |
| Documents lisibles | Aucune : le Drive n'est jamais une source | Miroir généré, en lecture seule |

- En cas de désaccord :
  - pour une définition (schéma, règle, garde), Git l'emporte sur Supabase ;
  - pour un état vivant, Supabase l'emporte, puis l'export du jour le fixe dans le registre ;
  - le Drive ne l'emporte jamais.
- **Reconstructible veut dire** : une base vide qui reçoit les migrations du dépôt dans l'ordre obtient exactement le schéma de production (tables, vues, fonctions, déclencheurs, tâches pg_cron, politiques). Les données viennent ensuite de l'export du registre, ou de données synthétiques en CI.
- Tout objet SQL de production naît d'une migration. Les fichiers de `supabase/workgraph/` sont convertis en migrations datées, et aucune modification n'est faite à la main dans la console.
- Un test de CI démarre un Postgres vide, applique les migrations, charge les données synthétiques et calcule l'empreinte du schéma.
- Chaque jour, une tâche compare cette empreinte à celle de la production. Un écart est un incident qui bloque les fusions jusqu'à ce qu'une migration l'explique.
- Chaque jour, un export en formats ouverts (SQL du schéma, JSON des tables d'état) part vers le registre privé depuis le poste. Les données du patrimoine ne passent jamais par le dépôt public ni par GitHub Actions.

## Conséquences
- La perte du projet Supabase coûte au plus une journée d'état, et rien de la définition.
- Un écart entre le dépôt et la production est visible sous 24 heures au lieu d'être découvert lors d'une panne.
- Les ADR 0001 et 0002 sont amendés dans ce sens ; la projection publique (ADR 0004) et les reçus (ADR 0012) reposent sur cette hiérarchie.

## Amendement proposé — fidélité au mandat
La source de vérité est définie par type d'objet : Git pour les contrats techniques, Supabase pour l'état opérationnel, Workspace pour les documents natifs de conception et de pilotage désignés comme canoniques, registre privé pour le patrimoine protégé. Un miroir reste non autoritatif. Les données privées ne sont jamais publiées ; leur traitement suit les permissions et classifications applicables. Les divergences bloquent uniquement les promotions dépendantes. La reconstruction et la restauration doivent être éprouvées ; une sauvegarde quotidienne ne prouve pas à elle seule un RPO de 24 heures.
