# ADR 0031 — V6, dépôt maître : ses règles valent pour tous les dépôts d'Amdkn

Date : 2026-12-15 · Statut : Proposée

## Contexte
Le 14 décembre 2026 à 23 h 51 UTC, Amadeus : « V6 doit devenir un home dépôt. Ça veut dire que les règles de V6 doivent s'appliquer à tout mon directoire GitHub. Tous les repositories, les actuels et les futurs. » Seules limites qu'il garde : le paiement et l'envoi de messages à l'extérieur. Jusqu'ici, seul V6 fusionnait seul ses PR vertes (« Fusion sans jamais rien demander », 13 décembre) et supprimait les branches fusionnées (`pr-autopilot.yml`). Les 21 dépôts actifs du compte avaient tous la fusion automatique, la suppression des branches fusionnées et la mise à jour des branches désactivées ; Aspace_OS_V3 empilait 28 PR ouvertes et Life-OS-2026 cinq.

## Décision
1. **Une seule source de règles.** `governance/fleet.json` dit qui est le propriétaire, quels dépôts sont gelés, la période de calme et les réglages voulus. La logique vit dans `fleet/` ; changer V6 change toute la flotte au passage suivant.
2. **Autopilote dans chaque dépôt.** Un fichier court, `.github/workflows/v6-autopilot.yml` (modèle `fleet/caller-template.yml`), appelle le workflow réutilisable `fleet-autopilot.yml` de V6 toutes les heures (dépôts publics) ou une fois par jour (dépôts privés, pour ménager les minutes Actions gratuites). Pour chaque PR d'une branche du dépôt vers la branche par défaut, il :
   - attend 30 minutes de calme après le dernier commit ;
   - applique la porte GO de V6 (ADR 0030) et, si un GO manque, laisse un seul commentaire par commit ;
   - exige des vérifications terminées sans échec et aucun conflit ; met à jour une PR en retard ;
   - sort une PR du brouillon puis la fusionne en fixant le commit vu (squash, sinon merge) ;
   - supprime la branche fusionnée si le réglage du dépôt ne l'a pas déjà fait, et seulement si personne n'y a poussé depuis.
   Il ne ferme jamais de PR et ne touche pas aux PR venues de forks. Un dépôt sans CI n'a pas de vérification à attendre : la PR y est fusionnée après la période de calme si elle est sans conflit et sans GO requis.
3. **Dépôts actuels et futurs.** `fleet-sync.yml` tourne chaque jour (et à chaque changement de `fleet/` ou `fleet.json`). Avec le secret `FLEET_TOKEN`, il parcourt tous les dépôts possédés non archivés et :
   - active la suppression des branches fusionnées, la fusion automatique et la mise à jour des branches (forks compris) ;
   - pose sur les dépôts publics l'ensemble de règles « Règles V6 — branche principale » : la branche par défaut ne peut être ni effacée ni réécrite ;
   - pose l'autopilote là où il manque, et le réactive si GitHub l'a mis en veille après 60 jours sans activité.
   Sans le jeton, il passe à blanc et écrit dans le résumé du job ce qui manque.
4. **Gelés.** Aspace_OS_V3, Aspace_OS_V5 et Aspace_OS_Archive sont des générations remplacées (ADR 0014) : ils reçoivent les réglages de nettoyage mais pas la fusion automatique. Amadeus les dégèle en retirant leur nom de `fleet.json`.
5. **Tout est réversible.** Un réglage se rebascule, un fichier se supprime, un ensemble de règles se retire. Rien ne supprime un dépôt, n'archive, ne ferme une PR ni ne touche à la sécurité du compte.

## Ce qui a été posé le 15 décembre 2026
- Les réglages des dépôts n'ont pas pu être écrits depuis la session de Claude : son accès à GitHub refuse toute écriture de réglages de dépôt. Ils le seront par `fleet-sync.yml` dès que `FLEET_TOKEN` existe.
- L'autopilote est posé et fusionné dans 16 des 17 dépôts actifs non gelés et non vides ; il fait déjà, sans les réglages, la fusion des PR vertes et la suppression des branches fusionnées, y compris celles de PR fusionnées plus tôt qui traînaient encore. Essai réel sur mimi le 15 décembre : passage réussi.
- city-office : la PR de l'autopilote (#1) reste ouverte, car le déploiement Vercel échoue déjà sur main ; elle sera fusionnée par la règle normale dès que Vercel repassera au vert.
- La synchronisation quotidienne a tourné à blanc sur les 128 dépôts du compte (dont les forks) : sans `FLEET_TOKEN`, elle n'écrit rien et liste ce qu'elle poserait.
- omk-services (OMK-DESKTOP-WEB-OS, 00-omk-landing-page) appartient à une organisation où l'application GitHub de Claude n'est pas installée : hors flotte tant qu'Amadeus ne l'y installe pas et ne l'ajoute pas à `fleet.json`.
- Les ensembles de règles sur dépôt privé demandent un forfait GitHub payant : non posés (limite paiement).

## Ce qui reste à Amadeus
Créer un jeton à grain fin (propriétaire Amdkn, tous les dépôts ; Administration, Contents, Pull requests et Workflows en lecture-écriture) et l'enregistrer comme secret `FLEET_TOKEN` de V6. Claude ne crée, ne lit ni ne tape aucun jeton (ADR 0003).

## Conséquences
- Les PR ne s'empilent plus : en une heure au plus après le calme, une PR verte est fusionnée et sa branche supprimée, partout.
- Les PR anciennes encore ouvertes (Life-OS-2026 #121–125, madinat-aspace-solarpunk #3) seront fusionnées au premier passage si elles sont vertes et sans conflit ; sinon elles restent ouvertes et l'autopilote dit pourquoi dans le résumé du job.
- Limite assumée : la suppression de branche après fusion se fait dans `fleet/autopilot.py`, hors de `.github/workflows/` ; la règle G3 ne la voit pas. Elle est voulue par Amadeus (« même les branches aussi », 13 décembre) et ne touche qu'une branche fusionnée et inchangée.
- À faire ensuite, avec le GO d'Amadeus (libellé `authority:s0`) : ajouter `fleet/` et `fleet-*.yml` à la règle G5, pour qu'un affaiblissement de l'autopilote de flotte demande aussi son GO.
