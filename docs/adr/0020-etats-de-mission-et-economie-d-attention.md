# ADR 0020 — États de mission et économie de l'attention

Date : 2026-12-13 · Statut : adoptée (mots d'Amadeus)

## Contexte
Amadeus l'a dit à chaque IA : « GO sur tout le lot » ; « tant que des tâches font partie d'un processus qui doit être terminé, tous les groupes doivent être lancés » ; « je ne sais même pas pourquoi tu me fais répéter le go » (session ChatGPT « Analyse V5 GitHub », 3 décembre 2026). La constitution « AMADEUS DOT » rédigée par ChatGPT le 3 décembre (session « Liberty Ride 2.5 ») en tire des règles et une machine à états.

## Décision
- « Go », « Continue », « Let's go » prolongent tout le mandat actif. Pas de micro-validation pour une action ordinaire, autorisée et réversible.
- Une question à Amadeus n'existe que pour une décision substantielle : une seule question, avec une recommandation, et le travail indépendant continue pendant l'attente.
- Ce qui reste à Amadeus : clés, jetons, connexions, dépenses, signatures, et ce qui ne se défait pas.
- Toute mission suit une machine à états : `QUEUED`, `RUNNING`, `VERIFYING`, `REPAIRING`, `WAITING_EVENT`, `BLOCKED_AUTH`, `BLOCKED_HUMAN`, `BLOCKED_QUOTA`, `FAILED`, `COMMITTED`, `CANCELLED`.
- Une mission n'est jamais close sur « PR ouverte » ou « preview prête » : seulement sur un reçu (ADR 0012).
- Un battement de vie n'est pas un progrès : un heartbeat ne compte qu'avec un changement d'état.
- Idempotence : rejouer une étape ne répète aucun effet.

## Conséquences
- La taxe d'attention humaine (charte, section 10) compte chaque question posée sans décision substantielle derrière comme une faute du système.
- Le WorkGraph porte l'état de chaque mission dans cette liste et seulement celle-là.


## Amendement candidat — heartbeat durable (2026-12-21)

Le heartbeat est un signal de réveil, jamais une mission ou une preuve de livraison. Les automations, webhooks et agents interactifs sont des adaptateurs du même contrat : une clé de réveil stable identifie le créneau et une clé d'effet stable identifie la mission, l'action, la cible et la révision. La réception d'un signal n'accorde aucune autorité. La réservation doit être transactionnelle dans le WorkGraph, avec lease et fencing ; en l'absence de ce port, utiliser des partitions exclusives et ne pas prétendre offrir une réservation atomique. Avant effet, persister l'intention ; après effet, vérifier le reçu. Une interruption ambiguë exige réconciliation avant toute reprise, et un appel ne se rejoue que lorsqu'il est explicitement sûr. Les sous-états d'effet restent distincts des états de mission ci-dessus. Un résultat QUIET ne modifie pas l'état de mission. Une autorisation refusée ne constitue pas un incident à rerouter. Les primitives du prototype DeepSeek Super-Agent, Pi Durable (expérimental) et OpenClaw inspirent ce contrat sans imposer leurs runtimes. `workspace_fabric/heartbeat.js` fournit une logique pure candidate ; `node --test workspace_fabric/test_heartbeat.js` exerce les clés, décisions et reprises. Ce n'est ni un scheduler actif ni une preuve de claim transactionnel ou d'effet externe. Conserver la branche isolée jusqu'à intégration et tests end-to-end.
