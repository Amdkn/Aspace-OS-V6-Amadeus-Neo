# Décisions d'architecture V6

La charte de gouvernance V6 ([../GOUVERNANCE.md](../GOUVERNANCE.md)) rassemble ces décisions en règles de fonctionnement.

Chaque décision suit la même forme : contexte, décision, conséquences. Une décision remplacée reste ici, marquée comme telle. Un amendement s'ajoute en fin de décision, daté, sans réécrire le texte d'origine.

Les ADR 0018 à 0024 viennent de la lecture complète des sessions ChatGPT d'Amadeus (octobre à décembre 2026).

Priorités issues de la revue du 13 décembre 2026 : 1. hiérarchie des sources de vérité (0016, amendements 0001 et 0002) ; 2. chaîne de verdict (0012) ; 3. contrat des boucles et fin de vie de V5 (0009, 0010, 0014).

| N° | Décision | Statut |
| --- | --- | --- |
| 0001 | [Arborescence V6 à la racine du Drive : Tech OS, Life OS, Areas OS](0001-arborescence-drive-v6.md) | Adoptée · amendement proposé |
| 0002 | [Mémoire ChatGPT : export plus sessions lues dans l'interface, brut privé](0002-memoire-chatgpt.md) | Adoptée · amendement proposé |
| 0003 | [Zéro secret par défaut : Supabase tire l'API publique de GitHub](0003-zero-secret-tirage-github.md) | Adoptée, non appliquée · amendement proposé |
| 0004 | [Projection publique agrégée du WorkGraph, sans jeton](0004-projection-publique-workgraph.md) | Adoptée, non appliquée · amendement proposé |
| 0005 | [Métadonnées YouTube par oEmbed, sans clé](0005-youtube-oembed.md) | Adoptée |
| 0006 | [Antigravity comme équipe de techniciens, Claude comme vérificateur](0006-antigravity-techniciens.md) | Remplacée par [0012](0012-chaine-de-verdict.md) |
| 0007 | [Les travers de V5 que V6 évite](0007-travers-v5-evites.md) | Adoptée · amendement proposé |
| 0008 | [Un GO par processus](0008-un-go-par-processus.md) | Adoptée · amendement proposé |
| 0009 | [Contrat des boucles : cadence, budget, arrêt, propriétaire](0009-contrat-des-boucles.md) | Proposée |
| 0010 | [Cycle de vie des branches : une branche, une mission, une PR](0010-cycle-de-vie-des-branches.md) | Proposée |
| 0011 | [Routage des modèles : le local d'abord, la frontière sur incident mesuré](0011-routage-local-d-abord.md) | Proposée |
| 0012 | [Chaîne de verdict : le producteur n'est jamais le juge](0012-chaine-de-verdict.md) | Proposée |
| 0013 | [AMADEUS : Neo seule intelligence, le propriétaire seul arbitre](0013-amadeus-neo-seule-intelligence.md) | Proposée |
| 0014 | [Fin de vie de V5 : gel, inventaire, passeports, archivage](0014-fin-de-vie-v5.md) | Proposée |
| 0015 | [Une CI n'est verte que sur ce qu'elle a exécuté](0015-ci-verte-probante.md) | Proposée |
| 0016 | [Hiérarchie des sources de vérité ; Supabase reconstructible depuis le dépôt](0016-sources-de-verite-supabase-reconstructible.md) | Proposée |
| 0017 | [Un seul écrivain par ressource : une identité et un bail par agent](0017-une-identite-et-un-bail-par-ecrivain.md) | Proposée |
| 0018 | [Les sept actifs souverains structurent V6](0018-sept-actifs-souverains.md) | Adoptée (principe) · découpage proposé |
| 0019 | [Les neuf invariants du L0 de V6](0019-neuf-invariants-l0.md) | Proposée, à ratifier par Amadeus |
| 0020 | [États de mission et économie de l'attention](0020-etats-de-mission-et-economie-d-attention.md) | Adoptée |
| 0021 | [La priorité n'est pas la séquentialité ; l'ambition fixe le périmètre](0021-priorite-n-est-pas-sequentialite.md) | Adoptée |
| 0022 | [Le benchmark de souveraineté devient une suite de tests](0022-benchmark-de-souverainete.md) | Proposée |
| 0023 | [Des rôles par contrat ; l'affectation des modèles dans une table révisable](0023-roles-par-contrat-routeur-de-capacites.md) | Adoptée (principe) · table proposée |
| 0024 | [Une première entreprise réelle comme terrain de l'Enterprise Factory](0024-liberty-ride-premier-organisme.md) | Proposée |
| 0025 | [Carte des thèmes YouTube : taxonomie publique, titres privés, liens en hypothèse](0025-carte-des-themes-youtube.md) | Adoptée |
| 0026 | [Intégrer les primitives de V5 sans reconstruire de bibliothèque de modules](0026-primitives-v5-sans-bibliotheque.md) | Adoptée |
| 0027 | [Plan stratégique : les 101 dépôts de V5 triés en quatre verdicts, par chaîne de l'Atelier](0027-plan-strategique-modules-v5.md) | Adoptée |
| 0028 | [Un journal V6 en ajout seul, chaîné et vérifié par la CI](0028-journal-en-ajout-seul.md) | Proposée |
| 0029 | [Une ontologie V6 en formats ouverts : objets, liens, actions](0029-ontologie-en-formats-ouverts.md) | Proposée |
| 0030 | [Les règles GO d'Amadeus appliquées par le système](0030-porte-go-appliquee-par-le-systeme.md) | Proposée |
| 0031 | [V6, dépôt maître : ses règles valent pour tous les dépôts d'Amdkn](0031-v6-depot-maitre-de-la-flotte.md) | Proposée |
| 0032 | [Plomberie déterministe entre Google Workspace, Supabase, GitHub et Vercel](0032-plomberie-deterministe-workspace.md) | Proposée |
| 0033 | [NEO-R04 : un routeur souverain inspiré de la méthode Fugu](0033-neo-r04-routeur-souverain.md) | Proposée |
| 0034 | [Le chef d'orchestre souverain : AMADEUS Nano, ses propres poids, les cinq principes de « Fuck Anthropic »](0034-chef-orchestre-souverain-amadeus-nano.md) | Proposée |
