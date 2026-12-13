# ADR 0017 — Un seul écrivain par ressource : une identité et un bail par agent

Date : 2026-12-13 · Statut : proposée

## Contexte
V5 réglait la concurrence par une convention écrite (`02_Factory/writerlock.md`), que rien ne faisait respecter. Ses branches portent neuf identités d'auteur. Dans V6, 14 applications GitHub ont accès au dépôt. Plusieurs agents, workflows et fonctions peuvent écrire le même fichier, la même branche ou la même table sans le savoir. Le dernier qui écrit gagne, et l'historique ne dit plus qui a fait quoi.

## Décision
- **Une identité par agent.** Chaque agent a sa propre identité d'auteur Git et, quand il agit sur GitHub, sa propre application ou son propre jeton à droits limités. Une identité partagée entre deux agents est refusée. Le reçu (ADR 0012) nomme cette identité.
- **Un bail par ressource.** Avant d'écrire, un agent prend un bail en base sur la ressource. Une ressource est une branche, un fichier, une table ou une mission. La table de baux porte la ressource, le titulaire, la mission et l'échéance.
  - Un seul bail actif par ressource. Le bail expire seul : un agent arrêté ne bloque pas la ressource indéfiniment.
  - Une écriture sans bail, ou sous le bail d'un autre, est refusée par un garde, et l'agent s'arrête.
- **Une porte par table.** Chaque table d'état a une seule fonction d'écriture, comme `v6_autoclose` pour la clôture des missions. Les agents n'écrivent pas directement dans les tables.
- **Un écrivain par fichier généré.** Un fichier produit par un générateur (index, miroir, projection) n'a qu'un écrivain, déclaré dans l'entrée de boucle de l'ADR 0009. Une PR qui modifie un fichier généré à la main est refusée par la CI.
- **Moindre privilège pour les applications GitHub.** Chaque application a les droits minimaux pour sa tâche. La liste est revue à chaque nouvelle vague, et une application sans usage est retirée. Ce retrait entre dans la liste groupée (ADR 0008).

## Conséquences
- Deux agents ne peuvent plus se marcher dessus en silence : le second échoue tout de suite, avec le nom du titulaire du bail.
- L'historique Git et les reçus attribuent chaque changement à un agent identifiable.
- Le nombre d'applications et d'identités devient une mesure suivie, plus une découverte d'audit.
