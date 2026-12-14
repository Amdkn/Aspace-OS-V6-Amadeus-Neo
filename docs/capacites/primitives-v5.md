# Primitives et valeurs de V5 intégrées dans V6

Source : `registry/primitives_v5.json` (fait foi), V5 à la révision `bfc82ce`. Décision : ADR 0026. Aucun module V5 n'est recopié : chaque ligne est une règle ou un contrat que V6 tient avec sa preuve.

Statuts : **présent** (V6 le tient déjà, preuve citée), **contrat** (la règle est posée, la mesure reste à brancher), **à porter** (une mission est ouverte).

| N° | Primitive | Valeur | Actif | Statut | Porteur |
| --- | --- | --- | --- | --- | --- |
| P01 | Reçu d'exécution commun | Rien n'est vrai sans reçu : agent, harnais, modèle, empreinte des entrées et du diff, contrôles rejoués, coût. | Evidence Engine | à porter | Antigravity |
| P02 | Verdict « vérifié » seulement sur contrôles rejoués | « verified » exige au moins un contrôle et tous les codes de sortie à zéro ; un diff vide n'est jamais un succès. | Evidence Engine | présent | Dot |
| P03 | Un mandat, un espace de travail isolé | Chaque agent travaille dans son propre worktree ; rien n'entre sans vérification indépendante. | Execution Engine | présent | Antigravity |
| P04 | Exactement une fois par requestId | Points de reprise durables ; une requête rejouée ne produit jamais deux effets ; seuls les outils sûrs sont rejoués. | Execution Engine | présent | Antigravity |
| P05 | Présence par battement de cœur, pas par cron | Un démon se réveille sur événement et hiberne à coût nul ; sa présence se prouve par heartbeat. | Execution Engine | contrat | Antigravity |
| P06 | Parler seulement quand quelqu'un doit agir | Discipline d'attention : un message n'existe que s'il change ce que fait un humain. | Constitution | présent | Muse |
| P07 | Tout est plugin, composable dans l'espace et le temps | Une capacité se branche par contrat, jamais par réécriture du cœur. | Capability Bridge | contrat | Antigravity |
| P08 | Rigs déclaratifs : meneur, ouvrier, relecteur | Les sièges sont déclarés, pas improvisés ; le relecteur n'est jamais l'ouvrier. | Holon Registry | présent | Dot |
| P09 | Boucle d'apprentissage fermée et compétences auto-écrites | Chaque mission réussie laisse une compétence réutilisable ; chaque échec, une règle. | Memory Fabric | à porter | Muse |
| P10 | Raffinement récursif par la preuve | On améliore seulement ce qu'une mesure montre meilleur. | Evidence Engine | présent | Dot |
| P11 | Passerelle de confiance, exécution non fiable, politique dans le code | Les secrets restent derrière la passerelle ; ce qui exécute ne reçoit que le strict nécessaire ; la règle vit en SQL et en CI. | Capability Bridge | présent | Antigravity |
| P12 | Collègues persistants avec leur propre espace | Un agent a une identité, une mémoire et un poste de travail qui survivent à sa machine. | Holon Registry | présent | Muse |
| P13 | Acceptation d'une fusion par (H, C, D) | Les hold-outs verts sont un veto ; une fusion sans progrès mesurable est rejetée comme no-op. | Evidence Engine | contrat | Dot |
| P14 | Budget d'expérience fixe | Une expérience : une seule modification, une minuterie, coût monétaire zéro. | Execution Engine | contrat | Antigravity |
| P15 | Source unique, un écrivain, un validateur | Un état n'a qu'un fichier qui le porte, un écrivain qui le change et un validateur qui le juge. | Constitution | présent | Dot |
| P16 | Clean-room pour toute source sans licence | Un fork sans licence est une référence seule : rien n'est copié, tout est réécrit depuis la spécification. | Holon Registry | présent | Dot |
| P17 | Veille à cinq filtres avant toute adoption | Dédoublonner, vérifier l'authenticité, mesurer le risque, estimer la durabilité, choisir le vecteur d'entrée. | Capability Bridge | à porter | Muse |
| P18 | Inférence locale d'abord, frontière sur incident | Une requête traverse local, gratuit puis distant ; une panne de fournisseur ne casse pas la requête. | Capability Bridge | présent | Antigravity |
| P19 | Une seule mémoire partagée lisible par tous les harnais | Un fait écrit par un agent est relu par un autre ; aucune mémoire en double. | Memory Fabric | contrat | Antigravity |
| P20 | Un monde spatial unique pour voir le travail | Citadelle au centre (A0 et les huit domaines de vie), anneau routier des flux, districts par famille de capacités ; un agent visible déclenche une action réelle. | WorkGraph | à porter | Antigravity |
| P21 | Journal en ajout seul, vérifiable contre un commit | La mémoire ne se réécrit pas ; on vérifie un journal contre un commit Git explicite. | Memory Fabric | contrat | Dot |
| P22 | Porte sémantique avant fusion | Une modification est validée sur sa forme et ses invariants, pas sur un simple balayage de texte. | Evidence Engine | contrat | Dot |

Bilan : 11 présentes, 7 en contrat, 4 à porter.
