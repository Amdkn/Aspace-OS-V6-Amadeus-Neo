# ADR 0015 — Une CI n'est verte que sur ce qu'elle a exécuté

Date : 2026-12-13 · Statut : proposée

## Contexte
L'audit de V5 relève, dans le workflow de déploiement, un `|| true`, une étape SSH ignorée et `submodules: false` : le vert ne prouvait rien. V6 refait la même chose. Dans `.github/workflows/w09-autoclose.yml` (lignes 49 à 52), quand les secrets manquent, l'étape d'écriture affiche « aucune écriture » puis fait `exit 0`. L'exécution est verte alors que la mission n'a pas été close.

## Décision
- Une exécution verte affirme que chaque étape a fait ce que son nom annonce. Une étape qui ne peut pas agir a deux options :
  - échouer ;
  - ou ne pas s'exécuter, parce qu'elle est portée par un job distinct dont la condition `if:` est visible. Le job apparaît alors « ignoré », jamais « réussi ».
- Dans les workflows de preuve et de livraison, un lint refuse :
  - `|| true` ;
  - `continue-on-error: true` ;
  - `exit 0` dans une branche conditionnelle ;
  - `set +e` ;
  - les sous-modules désactivés quand le dépôt en déclare.
  Une exception passe seulement avec un commentaire `# neutre : <raison>` sur la ligne, et la raison est relue en revue.
- Une étape qui écrit vérifie son effet, et pas seulement le code de retour de l'appel. C'est déjà le cas dans `w09-autoclose.yml` : la réponse doit valoir `done` ou `already_done`.
- Seule une exécution qui a écrit peut servir de preuve dans un reçu (ADR 0012). Une exécution ignorée ou neutre n'en produit pas.
- `w09-autoclose.yml` est corrigé : l'écriture sort dans un job conditionné, et elle passe au tirage sans secret de l'ADR 0003.

## Conséquences
- Le tableau des exécutions se lit sans ouvrir les journaux : vert veut dire fait, ignoré veut dire non fait.
- Certaines exécutions passeront du vert au gris ou au rouge. C'est l'état réel qui apparaît, pas une régression.
- Le lint est lui-même une étape de CI couverte par cette règle.
