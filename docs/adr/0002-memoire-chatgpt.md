# ADR 0002 — Mémoire ChatGPT : export plus sessions lues dans l'interface

Date : 2026-12-13 · Statut : adoptée

## Contexte
L'export ChatGPT converti en Markdown contient 902 conversations et s'arrête au 3 décembre 2026. L'interface montre des sessions plus récentes absentes de l'export, et une organisation (projets, dossiers Espace) que l'export ne garde pas.

## Décision
- Source 1 : l'export Markdown, ingéré tel quel (identifiant, dates, nombre de messages, empreinte) dans le registre privé et en base.
- Source 2 : les sessions absentes de l'export, lues dans l'interface depuis le navigateur du propriétaire, enregistrées en Markdown dans le registre privé avec la date de lecture.
- La structure de l'interface (projets, dossiers Espace) est relevée et sert au classement par OS et par domaine.
- Le classement est fait par règles explicites et versionnées, pas par un modèle. Ce qui ne se classe pas va dans « À classer », jamais dans un domaine deviné.
- Les conversations personnelles sensibles sont comptées, jamais titrées dans un document partagé.

## Conséquences
- La mémoire est complète jusqu'au jour de lecture, sans attendre un nouvel export.
- Un nouvel export se fusionne par identifiant ; une session déjà lue dans l'interface n'est pas dupliquée.
- La lecture par l'interface dépend du rendu de la page ; elle est faite à la demande, pas en boucle.

## Amendement 2026-12-13
Statut : proposé, issu de la revue d'architecture du 13 décembre 2026.
- Une lecture dans l'interface ne vaut pas l'export. Le rendu de la page peut tronquer ou paginer une longue conversation, et rien ne mesure sa complétude.
- Chaque entrée porte sa provenance, `source = export` ou `source = interface`, avec le nombre de messages vus et la date de lecture.
- Au prochain export, l'entrée d'export remplace la lecture d'interface de même identifiant. L'écart entre les deux nombres de messages est relevé.
- Le volume de « À classer » est publié chaque semaine, en nombre seulement. Ces entrées forment le jeu d'entraînement et d'évaluation du juge (ADR 0012). Les règles versionnées tranchent ensuite.
- Le registre privé reste la source de cette mémoire (ADR 0016).


## Amendement D05 — fidélité d'ambition (2026-12-21)

**Statut : correction candidate sur branche de revue, sans promotion en production.**

Une exportation ou un inventaire de conversations ne démontre pas la complétude de la mémoire ni l'assimilation de son contenu. La clarification distingue énoncé humain, citation relayée d'un autre agent, réponse du modèle, événement automatique et contenu manquant. Les modèles peuvent proposer une classification sémantique documentée ; l'identité des événements, la déduplication, les rapprochements et la provenance sont vérifiés par règles reproductibles. Toute fusion sémantique reste traçable à ses sources et ne réactive aucun engagement ancien par défaut.
