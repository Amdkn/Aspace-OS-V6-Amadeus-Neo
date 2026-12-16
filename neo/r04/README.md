# NEO-R04 — le routeur souverain d'Amadeus Neo

Inspiré de la méthode publiée par Sakana (Fugu, Trinity, Conductor), construit chez nous, sans modèle payant par défaut. Décision : [ADR 0033](../../docs/adr/0033-neo-r04-routeur-souverain.md).

## Ce qu'il fait
1. **Tête de sélection** (`head.py`) : lit la tâche et l'état de mission, donne une probabilité par exécutant, sans générer de texte. Entraînée comme Fugu : imitation d'une distribution douce (perte KL), puis réglage des seules valeurs singulières par sep-CMA-ES (`sepcma.py`).
2. **Politique souveraine** (`policy.py`) : local d'abord ; palier suivant seulement sur incident mesuré ; refus = autre fournisseur au même palier ; privé jamais hors local ; payant jamais sans GO.
3. **Chef d'orchestre** (`conductor.py`) : écrit un flux de cinq étapes au plus (seul, producteur puis vérificateur d'un autre fournisseur, meilleur-de-N puis synthèse), au format de Fugu Ultra.
4. **Journal des décisions** (`journal.py`) : chaque routage, exécution et verdict, chaîné et local (`~/.aspace/neo-r04/decisions.jsonl`). Le juge final est Amadeus : ses verdicts deviennent les étiquettes du prochain entraînement.

## Utilisation (Python standard, modèles locaux via Ollama)
```
python3 -m neo.r04 router "Écris une fonction Python qui trie le registre" --tests
python3 -m neo.r04 executer "Calcule 12 * 7 + 3"
python3 -m neo.r04 juger <decision> --faux --meilleur local-raisonnement
python3 -m neo.r04 entrainer
python3 -m neo.r04 journal --verifier
```
Les exécutants sont des lignes de `pool.json` : changer de modèle ne touche pas au harnais.

## Preuve
`python3 -I neo/r04/tests/test_r04.py` (CI : `neo-r04-proof.yml`). Banc synthétique (`resultats/banc-synthetique.json`) : sur 120 tâches jamais vues, le routeur atteint 79 % de réussite attendue contre 59 % pour le meilleur exécutant seul (plafond 83 %), zéro appel payant. C'est une simulation : elle prouve la mécanique, pas les forces réelles des modèles locaux. La vraie mesure vient des verdicts d'Amadeus.
