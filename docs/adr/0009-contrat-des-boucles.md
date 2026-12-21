# ADR 0009 — Contrat des boucles : cadence, budget, arrêt, propriétaire

Date : 2026-12-13 · Statut : proposée

## Contexte
V5 a tourné à vide : environ 107 commits « aucun avancement » en 12 heures, soit de l'ordre de 780 exécutions de CI par jour, et des branches poussées toutes les 30 minutes environ. Rien ne disait combien une boucle avait le droit de consommer, ni quand elle devait s'arrêter. Quatre workflows planifiés de V5 tournent encore, dont un répartiteur d'agents toutes les 6 heures avec `contents: write`.
V6 a déjà ses boucles : `w09-autoclose.yml` (chaque jour à 06:17 UTC), `sovereignty-benchmark.yml` (chaque lundi), et le tirage pg_cron de l'ADR 0003. Aucune ne déclare de budget ni de condition d'arrêt.

## Décision
- Une boucle est toute exécution répétée sans geste humain : `schedule:` d'un workflow, tâche `pg_cron`, agent relancé, boucle interne d'un script.
- Chaque boucle a une entrée dans un registre versionné du dépôt, qui porte :
  - **cadence** : l'expression cron ou l'événement déclencheur ;
  - **budget** : exécutions par jour, minutes de calcul par jour, dépense en dollars par mois (0 par défaut) ;
  - **condition d'arrêt** : succès atteint, échéance datée, et coupe-circuit ;
  - **propriétaire** : une mission ouverte du WorkGraph ; une boucle sans mission ouverte s'arrête ;
  - **ressources écrites** : ce que la boucle a le droit de modifier (voir ADR 0017).
- Coupe-circuit par défaut, sauf valeur plus stricte dans l'entrée :
  - 3 échecs consécutifs ;
  - 10 exécutions de suite sans changement d'état ;
  - dépassement d'un des budgets.
  La boucle se suspend elle-même, enregistre la cause et remonte une seule ligne dans la liste groupée (ADR 0008). Elle ne repart que sur une nouvelle entrée ou un GO.
- Une boucle n'écrit que sur changement d'état. Elle ne crée ni commit, ni branche, ni issue, ni ligne de journal pour dire « rien à faire » ; ce constat va dans le résumé de l'exécution.
- Toute boucle a une durée maximale (`timeout-minutes`) et un groupe de concurrence : deux exécutions de la même boucle ne se chevauchent pas.
- Un test de CI lit chaque `schedule:` des workflows et chaque `cron.schedule` du SQL, et échoue si l'entrée du registre manque, est incomplète ou désigne une mission close.

## Conséquences
- Le coût maximal de chaque boucle est connu avant qu'elle tourne, et une boucle qui tourne à vide s'arrête d'elle-même en moins de 10 exécutions.
- Les boucles existantes de V6 reçoivent leur entrée avant toute nouvelle planification ; les boucles de V5 relèvent de l'ADR 0014.
- Le routage des modèles (ADR 0011) compte « boucle détectée » parmi les incidents techniques mesurés, à partir de ce même coupe-circuit.

## Amendement proposé — fidélité au mandat
Distinguer boucle productive et service permanent de veille ou d'attente événementielle. Un service permanent possède un mandat durable, un budget et un état WAITING_EVENT ; dix observations sans événement ne constituent pas dix échecs. Le coupe-circuit protège les exécutions défaillantes, non l'attente normale. Reprise automatique sur événement admissible ou incident résolu dans le mandat ; aucune extension de permissions ou de budget.
