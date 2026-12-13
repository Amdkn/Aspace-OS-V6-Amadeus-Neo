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
