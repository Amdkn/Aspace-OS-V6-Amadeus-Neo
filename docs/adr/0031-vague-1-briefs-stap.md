# ADR 0031 — Vague 1 : sept briefs STAP prêts à confier aux techniciens

Date : 2026-12-14 · Statut : Proposée · Cite : ADR 0012, ADR 0027

## Contexte
L'ADR 0027 trie les 101 dépôts de V5 et ouvre la vague 1 : la vue Madinat des agents (chaîne 7), l'agent qui pilote Blender (chaîne 2) et le studio vidéo unique (chaînes 3 à 5). Sept de ces dépôts ont le verdict « passeport », tous sous licence MIT. L'ADR 0012 exige qu'un producteur reçoive un brief complet (mission, critère d'acceptation, fichiers attendus, commande de preuve, interdits) et qu'un juge d'un autre fournisseur rende le verdict. Rien de cela n'existait encore pour la vague 1 : un technicien ne pouvait pas commencer sans repasser par Amadeus.

## Décision
- `estate/stap/vague1.json` donne un brief par passeport : cubefarm, agent-office, BlenderWorld, video-director, flute, reanimate, claude-video. Chaque brief nomme le concept qui entre dans V6, ce qui reste dans V5, la mission, le critère d'acceptation, les fichiers attendus, la commande de preuve, le producteur, le juge et ses dépendances.
- Les concepts ont été relevés en lisant chaque dépôt à sa révision observée. Aucun code n'est copié : le concept est réécrit et testé dans V6.
- Les producteurs sont Antigravity (Google) et ChatGPT (OpenAI) ; le juge est Claude (Anthropic). Le test refuse un brief dont le juge a le même fournisseur que le producteur.
- Ordre : cubefarm, agent-office, BlenderWorld et video-director partent ensemble ; flute attend cubefarm ; reanimate et claude-video attendent video-director, car claude-video se rejoue sur une vidéo rendue localement par le studio, jamais en ligne.
- `estate/stap/tests/test_vague1.py` tient le registre et les briefs alignés : chaque passeport de vague 1 a un brief, licences et chaînes concordent, fichiers dans les zones de travail de V6, dépendances sans cycle, interdits communs présents.

## Conséquences
- Antigravity peut lancer quatre missions en parallèle sans question à Amadeus. Chaque livrable arrive en PR en brouillon, rejouée, jugée, puis fusionnée par l'autopilote si la porte GO ne la retient pas.
- city-office (verdict « contrat », sans licence) n'a pas de brief de portage : sa disposition est réécrite dans la vue Madinat par le brief cubefarm.
- Les crédits payants d'un générateur restent hors de ces briefs : ils attendent le GO d'Amadeus.

## Exécution du 14 décembre 2026
Le 14 décembre à 13 h 29 UTC, Amadeus a demandé de poursuivre l'intégration sans nouveau coût, sans nouvel accès et sans changement de production. Claude a donc produit lui-même les quatre premières missions, sur une branche, sans PR : machine d'états des missions (cubefarm), postes d'agents (agent-office), évaluateur rendu contre référence (BlenderWorld) et reçu de vidéo rendue (video-director). Pour respecter l'ADR 0012, le producteur devient Claude et le juge devient Antigravity (Google). Les fiches indiquent « produite, en attente du juge ». Dans la même session, flute (schéma de scène et scène d'accueil) et reanimate (recettes admises sur reçu vérifié) ont suivi, puisque leurs dépendances étaient produites. claude-video reste à produire : il se rejoue sur une vidéo locale, et une extraction YouTube distincte est déjà en cours ailleurs.
