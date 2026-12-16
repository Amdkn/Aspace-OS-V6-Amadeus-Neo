# ADR 0033 — NEO-R04 : un routeur souverain inspiré de la méthode Fugu

Date : 2026-12-16 · Statut : Proposée

## Contexte
Le 16 décembre 2026, Amadeus rappelle que Sakana Fugu est une inspiration pour construire la tête d'attention, le routeur d'Amadeus Neo, et non un service à louer. Sa base est son artefact « Fuck Anthropic » (7 décembre 2026) : le harnais est l'actif et le modèle une pièce remplaçable (ADR 0006), les paliers locaux d'abord et la frontière seulement en escalade, Amadeus juge et aucun fournisseur ne se note, les formats sont ouverts et les données privées restent en local.

Sakana a publié la méthode (Fugu, arXiv 2606.21228 ; Trinity, ICLR 2026 ; Conductor, ICLR 2026) : une tête de sélection lit l'état caché et choisit un exécutant sans générer de texte ; elle apprend d'abord à imiter une distribution douce des réussites mesurées, puis seules ses valeurs singulières sont réglées par sep-CMA-ES ; un chef d'orchestre écrit des flux de cinq étapes au plus avec accès isolés. Ni poids ni code ne sont publiés.

## Décision
1. **NEO-R04 vit dans `neo/r04/`**, en Python standard, avec des modèles locaux (Ollama) par défaut. Un exécutant est une ligne de `pool.json`.
2. **La tête de sélection suit la méthode publiée** : imitation KL puis sep-CMA-ES sur les valeurs singulières. Elle lit aussi l'état de mission (privé, tests, criticité, domaine, saga, phase).
3. **La souveraineté est une règle de code** (`policy.py`) : local d'abord ; palier suivant seulement sur incident mesuré (délai, indisponible, boucle, preuve rouge, ADR 0011) ; sur refus, autre fournisseur au même palier, jamais de montée ; privé jamais hors local ; aucun exécutant payant sans GO explicite ; Sakana Fugu n'apparaît que comme comparaison, jamais routé.
4. **Aucun fournisseur ne se note** : un vérificateur est toujours d'un autre fournisseur que le producteur, et le juge final de chaque flux est `amadeus` (ADR 0012, 0013).
5. **Le journal des décisions est local, en ajout seul et chaîné** (même règle qu'ADR 0028). Les verdicts d'Amadeus sont les seules étiquettes qui remplacent l'amorce.

## Conséquences
- Le banc synthétique montre que la mécanique apprend à router (79 % contre 59 % pour le meilleur exécutant seul). Il ne mesure pas encore les modèles locaux réels.
- Prochaines phases : brancher Ollama sur la machine d'Amadeus, router les vraies missions V6, entraîner sur ses verdicts, puis apprendre le chef d'orchestre (récompense de Fugu Ultra déjà codée).
- Écart à trancher par Amadeus : ADR 0011 dit de ne jamais agir sur un refus, son artefact dit de changer de fournisseur sur refus. NEO-R04 applique l'artefact sans montée de palier.
