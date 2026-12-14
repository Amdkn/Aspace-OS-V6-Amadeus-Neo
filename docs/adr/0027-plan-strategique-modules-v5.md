# ADR 0027 — Plan stratégique : les 101 dépôts de V5 triés en quatre verdicts, par chaîne de l'Atelier YouTube

Date : 2026-12-14 · Statut : Adoptée

## Contexte

V5 tenait 109 sous-modules (101 dépôts distincts, plusieurs rangés dans deux familles). Ils ont fait sa richesse et sa lourdeur : on les ajoutait au fil des vidéos regardées, sans décider ce que chacun apportait. L'ADR 0026 a extrait leurs valeurs en 22 primitives. Il reste à dire, dépôt par dépôt, ce que V6 en fait, et dans quel ordre.

L'historique YouTube (ADR 0025) dit où est la valeur : le cœur est l'intersection IA × 3D × animation, et l'Atelier YouTube la découpe en sept chaînes de production.

## Décision

Chaque dépôt de V5 reçoit exactement un verdict dans `registry/modules_v5.json` :

1. **passeport** : son code entre en V6 par un passeport STAP (ADR 0012), et seulement avec une licence permissive. 9 dépôts, tous MIT.
2. **contrat** : sa valeur entre comme primitive ou règle V6, son code reste en V5. 29 dépôts.
3. **outil** : il est utilisé depuis l'extérieur par le pont de capacités, jamais copié. 35 dépôts. Une licence AGPL ou GPL tombe toujours ici ou en réserve.
4. **réserve** : il reste en V5, et une mission qui en a besoin le réveille. 28 dépôts.

L'ordre suit l'Atelier, pas les familles de V5 :

- **Vague 1** (passeports et contrats qui servent tout de suite une chaîne) : la vue Madinat des agents (cubefarm, agent-office, city-office, chaîne 7), l'agent qui pilote Blender (BlenderWorld, chaîne 2), le studio vidéo unique (video-director, flute, reanimate, claude-video, chaînes 3 à 5).
- **Vague 2** : compétences vidéo absorbées par le studio, son, tuteur personnel, mémoire partagée, pont d'outils d'agents.
- **Vague 3** : runtimes, inférence locale, prévision, trading en lecture seule, moteur Money Maker.

Le test `registry/tests/test_modules_v5.py` fait respecter quatre règles : tout dépôt de `.gitmodules` à bfc82ce a un verdict, un passeport exige une licence permissive, aucun sous-module ne revient dans V6, et chacune des sept chaînes est servie.

## Conséquences

- V6 ne redevient pas une bibliothèque : un dépôt n'y entre qu'avec un passeport, et le passeport dit quel actif souverain il renforce.
- La première preuve est la vue Madinat (P20), confiée à Antigravity : elle réécrit la disposition de city-office en V6, sans copier son code, parce que ce dépôt n'a pas de licence (P16).
- Ajouter un dépôt plus tard veut dire lui donner un verdict dans le registre. Le test échoue sinon.
- Les verdicts sont révisables : changer un verdict, c'est une ligne dans le registre et une PR.
