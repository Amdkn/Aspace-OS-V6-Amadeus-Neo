"""NEO-R04 : le routeur souverain d'Amadeus Neo, inspiré de la méthode publiée de Sakana Fugu.

Fugu (rapport technique, juin 2026), Trinity et Conductor (ICLR 2026) montrent qu'un petit modèle
entraîné à choisir et à coordonner d'autres modèles fait mieux que chacun d'eux seul. NEO-R04 reprend
la méthode, pas le service :

- encoder.py   : l'état de la tâche et de la mission en vecteur (sans dépendance, ou par un modèle local) ;
- head.py      : la tête de sélection (étape 1 de Fugu : imitation d'une distribution douce, perte KL),
                 puis le réglage des seules valeurs singulières par sep-CMA-ES (étape 2 de Fugu) ;
- sepcma.py    : sep-CMA-ES, la stratégie évolutionnaire de Trinity et Fugu ;
- conductor.py : le chef d'orchestre (Fugu Ultra / Conductor) : un flux de cinq étapes au plus ;
- policy.py    : la souveraineté (ADR 0011, 0012, artefact « Fuck Anthropic ») ;
- journal.py   : chaque décision est écrite, chaînée, et jugée par Amadeus ;
- workers.py   : les exécutants (modèles locaux, outils déterministes, distants sur autorisation).

Bibliothèque standard uniquement : rien à installer pour router, entraîner ou vérifier.
"""
