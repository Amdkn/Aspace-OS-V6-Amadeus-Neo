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
