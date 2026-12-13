# ADR 0022 — Le benchmark de souveraineté devient une suite de tests

Date : 2026-12-13 · Statut : proposée

## Contexte
« Arbitrage des visions V6 » (11 décembre 2026) définit huit tests de souveraineté, jamais exécutés. « Modèle contre harness » (18 au 20 novembre 2026) pose qu'un modèle se juge sur une tâche identique avec un critère mesurable, et qu'un juge garde ses tests de sabotage pour lui. « Liberty Ride 2.5 » (4 décembre 2026) ajoute le benchmark économique de l'Enterprise Factory.

## Décision
Chaque test devient une mission du WorkGraph puis un test automatisé, avec un reçu :

| Test | Réussi quand |
| --- | --- |
| Model Swap | Une mission reprend avec un autre modèle sans perte d'état |
| Provider Kill | La perte d'un fournisseur n'arrête que ce qui en dépend directement |
| Interface Kill | L'état métier survit à la suppression d'une interface |
| Memory Recovery | La mémoire se reconstruit depuis le dépôt et le registre privé |
| Database Migration | Le WorkGraph se rejoue dans une base neuve depuis le dépôt |
| Crash Recovery | Une mission interrompue reprend sans répéter ses effets |
| Projection Rebuild | Toute projection se reconstruit depuis sa source |
| Human Override | Amadeus reprend la main à tout moment, et l'arrêt est respecté |

Benchmark économique, suivi à part : temps et capital pour créer une entreprise viable, travail humain nécessaire, part d'actifs réutilisés par la suivante, survie.

## Conséquences
- Les invariants 2, 3, 7 et 8 du L0 (ADR 0019) deviennent vérifiables.
- Le juge d'un test n'en est pas le producteur (ADR 0012) ; les mutations de sabotage du juge restent privées.
