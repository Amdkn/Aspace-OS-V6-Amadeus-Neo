# ADR 0021 — La priorité n'est pas la séquentialité ; l'ambition fixe le périmètre

Date : 2026-12-13 · Statut : adoptée (mots d'Amadeus)

## Contexte
Amadeus rejette chaque réduction de périmètre : « tu ne m'aides pas avec ta destruction de l'ambition » (ChatGPT, « Plan d'intégration A'Space V5 », 11 novembre 2026) ; « par tes réductions d'ambition je ne peux même pas te donner mes intentions » (13 décembre 2026). ChatGPT le formule le 4 décembre 2026 (« Liberty Ride 2.5 ») : « La priorité n'implique pas nécessairement la séquentialité » et « La rigueur scientifique doit augmenter la vitesse d'apprentissage, pas réduire arbitrairement le périmètre de l'ambition. »

## Décision
- L'ambition d'Amadeus fixe le périmètre ; le plan s'adapte, jamais l'inverse.
- Une priorité ordonne l'attention, pas l'exécution : tout front qui ne dépend pas d'un autre avance en parallèle.
- Le Modo de Volar sert de grille : vitesse (paralléliser, supprimer les temps morts), altitude (du correctif au système à la création de valeur), profondeur (code, données, tests réels, preuves), portée (tous les domaines nécessaires, sans réduire A'Space au dépôt ouvert).
- La rigueur sert à apprendre plus vite : on mesure, on ne coupe pas.

## Conséquences
- Un agent qui propose de réduire le périmètre doit le présenter comme une option d'Amadeus, jamais comme sa recommandation par défaut.
- Les Sagas et phases du WorkGraph peuvent tourner en parallèle quand leurs dépendances le permettent.


## Amendement D05 — fidélité d'ambition (2026-12-21)

**Statut : correction candidate sur branche de revue, sans promotion en production.**

Une priorité exprime l'ordre d'allocation des ressources, jamais un plafond de capacité ou l'obligation de terminer un front avant d'en expérimenter un autre. Les fronts indépendants peuvent progresser par contrats de dépendance explicites. Les limites techniques, les hypothèses de performance, les résultats observés et le statut commercial sont des états séparés. Une limitation issue d'un prototype ne devient pas une définition normative du produit. La réduction substantielle de l'objectif n'est pas une optimisation ordinaire.
