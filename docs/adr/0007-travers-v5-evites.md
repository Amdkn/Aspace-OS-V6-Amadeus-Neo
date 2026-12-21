# ADR 0007 — Les travers de V5 que V6 évite

Date : 2026-12-13 · Statut : adoptée

## Contexte
L'audit de V5 (3 décembre 2026) a établi pourquoi le projet s'est arrêté : beaucoup de structure déclarée, peu d'exécution prouvée.

## Décision
| Travers de V5 | Ce que fait V6 |
| --- | --- |
| Autonomie déclarée, jamais démontrée (« 24/7 » sur le papier) | Une mission ne passe à done qu'avec un reçu ; la couverture reste « partielle » tant que rien ne prouve le contraire |
| État en mémoire (planificateur en HashMap, reçu écrit après l'effet, rien après un redémarrage) | État en base, file d'événements à livraison unique, reçu dans la même transaction que le changement |
| « 578 holons » qui ne sont pas 578 agents (lancement simulé) | On ne compte que ce qui tourne : processus, exécutions, reçus |
| 101 sous-modules épinglés, méta-dépôt de 1 129 entrées | Un seul dépôt ; un fork n'entre qu'après son passeport STAP |
| Doctrine écrite comme consignes aux modèles (AGENTS.md) | Règles écrites en SQL et en CI : un garde refuse, un test échoue |
| Échafaudages vides créés d'avance | Un dossier, une table ou un holon naît avec un contenu et un test |
| Passations périmées (HANDOFF.md figé) | Registre daté, état lu en base, jamais recopié à la main |
| Le propriétaire doit redire GO à chaque étape | Un GO couvre le processus entier (ADR 0008) |

## Conséquences
- V6 avance plus lentement en surface et plus vite en réalité : chaque brique est prouvée avant la suivante.
- La structure A0 / Tech OS / Life OS / Areas OS de V5 est reprise ; sa mise en œuvre ne l'est pas.

## Amendement 2026-12-13
Statut : proposé, issu de la revue d'architecture du 13 décembre 2026.
Le tableau affirme « un garde refuse, un test échoue » sans nommer de garde. Chaque ligne nomme désormais le fichier qui la fait respecter. Une ligne sans garde est marquée « déclaré ».

| Travers de V5 | Garde exécutable dans V6 |
| --- | --- |
| Autonomie déclarée | Déclencheur de `20261212040000_workgraph_v2.sql` : pas de done sans reçu |
| État en mémoire | `supabase/workgraph/durable_outbox.sql` : reçu et archivage dans la même transaction |
| Holons simulés | Déclaré |
| Sous-modules, méta-dépôt | Déclaré ; **contredit** par 21 branches non fusionnées sur 23 → ADR 0010 |
| Doctrine en consignes | `supabase/workgraph/autoclose.sql`, `supabase/tests/workgraph_v2/*` |
| Échafaudages vides | Déclaré |
| Passations périmées | Déclaré |
| GO répété | Mesure seulement : `supabase/workgraph/human_attention_tax.sql` → ADR 0008 |

Travers ajoutés, chacun avec son ADR :

| Travers de V5 | ADR |
| --- | --- |
| Boucles sans budget ni arrêt | ADR 0009 |
| Branches orphelines | ADR 0010 |
| Escalade sur refus | ADR 0011 |
| Autojugement | ADR 0012 |
| Deux périmètres d'AMADEUS | ADR 0013 |
| Génération remplacée qui tourne encore | ADR 0014 |
| CI verte non probante (**contredit** par `w09-autoclose.yml`) | ADR 0015 |
| État non reconstructible | ADR 0016 |
| Écrivains concurrents | ADR 0017 |
| Contrats d'agents maintenus à la main (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`) | Évité : V6 n'en a aucun ; les briefs sont générés depuis le registre |

## Amendement proposé — fidélité au mandat
Les preuves conditionnent la promotion, non le droit de commencer un front indépendant (ADR 0021). Les prototypes et hypothèses sont explicitement étiquetés ; ils ne comptent pas comme production. Réutiliser les actifs V5 éprouvés après contrôle de compatibilité, sans réécriture automatique.
