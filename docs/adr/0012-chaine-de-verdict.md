# ADR 0012 — Chaîne de verdict : le producteur n'est jamais le juge

Date : 2026-12-13 · Statut : proposée · Remplace : ADR 0006

## Contexte
L'ADR 0006 confiait la production aux techniciens d'Antigravity (`agy`) et la vérification à Claude. Or `agy` peut lui-même faire tourner Claude : le même fournisseur produisait et jugeait. Cela contredit la règle du registre V6, « aucun fournisseur ne se note lui-même », et la règle de V5 « AMADEUS juge », restée sans mécanisme.
La table `aspace_v6.mission_receipt` n'enregistre que `verified_by`. Le producteur n'y figure pas, et rien n'interdit qu'il soit aussi le vérificateur.
V5 a déjà prouvé le mécanisme. `02_Factory/dispatch.py` lance un vrai processus par agent dans son propre worktree, et relève le PID, le diff, les contrôles et le reçu. `02_Factory/receipt.py` valide chaque reçu contre un schéma unique (`schemas/receipt.schema.json`). Un correctif resté sur une branche rejette une preuve quand la vérification modifie le diff.

## Décision
- **Produire.** Les techniciens produisent : Antigravity avec Gemini ou Claude, GPT, ou tout autre agent. Le producteur est un paramètre du brief, pas un rôle. Le brief fixe la mission, le critère d'acceptation, les fichiers attendus, la commande de preuve et les interdits. Le livrable est une PR en brouillon (ADR 0010).
- **Rejouer.** La commande de preuve est rejouée sur un runner propre (checkout neuf, sans état du producteur). Si la vérification modifie le diff, la preuve est rejetée.
- **Juger.** Le verdict est rendu par un juge distinct du producteur : autre modèle, autre agent et autre fournisseur. À défaut, c'est AMADEUS, c'est-à-dire l'arbitrage du propriétaire (voir ADR 0013).
- **Reçu.** Le reçu porte :
  - le producteur (`produced_by`) ;
  - le juge (`verified_by`) ;
  - l'URL publique de l'exécution rejouée ;
  - l'empreinte de la preuve et l'empreinte du diff jugé.
  Une migration ajoute `produced_by` à `mission_receipt`, avec une table qui associe chaque identité d'agent à son fournisseur. Un garde SQL refuse tout reçu dont le juge a le même fournisseur que le producteur. `ci` atteste le rejeu, il ne tient pas lieu de juge.
- **Schéma unique.** Le reçu suit un schéma JSON unique, validé à l'écriture.
- **Portage de V5.** Le concept de `dispatch.py` et `receipt.py` est porté sous passeport STAP : un processus par agent dans son worktree, un reçu validé contre le schéma, le rejet d'une preuve qui modifie le diff. Le code est réécrit et testé dans V6, pas copié.
- **Rôles.** Ils deviennent des capacités dans un registre (bâtir, planifier, configurer, découvrir, vérifier), et non des agents nommés.
- **Données Or.** Chaque arbitrage du propriétaire est enregistré comme donnée « Or » pour entraîner et évaluer le juge.

## Conséquences
- Une mission ne passe à done qu'avec deux éléments indépendants : un rejeu et un juge d'un autre fournisseur.
- La chaîne de verdict est la condition pour protéger `main` par un ruleset et laisser le Release Engine fusionner dans une enveloppe de GO (ADR 0008).
- Le reçu `ci` actuel de `v6_autoclose` reste valable pour la mission de test, mais pas pour une mission de production.

## Amendement proposé — vérification proportionnée
La production et les explorations indépendantes continuent pendant l'attente d'un juge. Les étapes intermédiaires réversibles peuvent être attestées par tests déterministes sans être déclarées production validée. Le verdict indépendant reste obligatoire pour la promotion de production selon le contrat de risque ; son absence bloque cette promotion, pas les autres missions. Aucun arbitrage humain simulé. Réutiliser une preuve encore applicable si le diff, les dépendances et le contexte de preuve sont inchangés. Le reçu mesure aussi l'effet attendu pour le bénéficiaire, pas seulement la conformité du diff.


## Amendement D05 — fidélité d'ambition (2026-12-21)

**Statut : correction candidate sur branche de revue, sans promotion en production.**

La responsabilité opérationnelle déléguée à A0 est distincte de la souveraineté humaine S0. A0 décide et exécute les travaux ordinaires réversibles entrant dans son mandat : analyse, spécification, expérimentation, correction et vérification. Le juge indépendant vérifie l'effet et les preuves, sans devenir un goulot d'étranglement de toute production. Les autorisations de promotion ou d'exposition ne sont pas des prérequis à la recherche isolée. Les anciens libellés assimilant A0 au propriétaire humain sont historiques ; voir ADR-0013.
