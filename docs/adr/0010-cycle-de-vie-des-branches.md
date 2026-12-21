# ADR 0010 — Cycle de vie des branches : une branche, une mission, une PR

Date : 2026-12-13 · Statut : proposée

## Contexte
V5 compte environ 200 branches distantes, dont environ 25 créées le 12 décembre sans pull request. V6 reprend le même pli : au moment de la revue, 21 branches sur 23 n'étaient pas fusionnées dans `main`, et la suppression automatique des branches fusionnées est désactivée. Une branche orpheline est du travail que personne ne voit, ne vérifie ni ne finit.

## Décision
- Une branche de travail n'existe qu'adossée à une mission ouverte. Son nom porte l'identifiant de la mission (par exemple `feat/v6-w09-m02-…`).
- Elle a une pull request en brouillon dans les 24 heures qui suivent son premier push. La PR nomme la mission et la commande de preuve.
- Une tâche planifiée, soumise au contrat de l'ADR 0009, signale chaque jour :
  - toute branche sans PR après 24 heures ;
  - toute branche sans commit depuis 7 jours ;
  - toute branche dont la mission est close.
  Ces branches sont marquées, puis proposées à la fermeture dans la liste groupée (ADR 0008).
- À la fusion, la branche est supprimée automatiquement (réglage du dépôt à activer).
- Une branche fermée sans fusion garde une trace : une étiquette `archive/<branche>` sur son dernier commit, puis suppression. La suppression est une étape irréversible : elle entre dans une enveloppe de GO.
- Branches longues autorisées, en liste fermée : `main`, `release/*`, `canary/*`. Toute autre branche longue demande un ADR.
- Rattrapage : chaque branche non fusionnée existante reçoit l'un de trois sorts, rattachée à une mission avec PR en brouillon, archivée par étiquette, ou fusionnée.

## Conséquences
- Le nombre de branches ouvertes suit le nombre de missions en cours, et non l'activité des agents.
- Un agent qui pousse sans mission voit sa branche signalée sous 24 heures.
- Le travail utile d'une branche abandonnée reste retrouvable par son étiquette d'archive.

## Amendement proposé — fidélité au mandat
Une mission peut porter plusieurs branches et PR indépendantes si leurs périmètres et dépendances sont tracés. La règle des 24 heures ne force pas une PR déclenchant un déploiement non autorisé : une branche et un checkpoint durable suffisent jusqu'au GO applicable. Ne pas découper artificiellement les missions pour satisfaire une métrique de branches.
