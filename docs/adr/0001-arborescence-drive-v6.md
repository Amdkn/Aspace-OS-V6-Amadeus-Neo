# ADR 0001 — Arborescence V6 à la racine du Drive

Date : 2026-12-13 · Statut : adoptée

## Contexte
V5 vit dans le Drive sous « A'Space V5 » et « A'Space OS ». V6 doit être à part, au même niveau, et reprendre le découpage qui a fait ses preuves en V5 : A0 au-dessus de trois systèmes, Tech OS, Life OS et Areas OS (domaines LD01 à LD08).

## Décision
- Un dossier racine « Aspace OS V6 - Amadeus Neo », à côté d'« A'Space OS », avec trois sous-dossiers : Tech OS, Life OS, Areas OS.
- Le Drive porte des documents lisibles : un index V6 à la racine, un index par OS, les décisions d'architecture. Il ne porte pas de copie brute.
- Le brut (exports, transcriptions, métadonnées personnelles) reste dans le registre privé et sur le poste. Le dépôt public ne porte que la technique et des données de test synthétiques.
- Pas de dossier vide créé « pour plus tard » : un dossier naît quand il a un contenu.

## Conséquences
- On retrouve V6 sans fouiller V5, et V5 reste intact en lecture.
- Chaque index renvoie vers la source (conversation, dépôt, mission) au lieu de la recopier, donc il ne se périme pas en silence.
- Les documents sensibles ne quittent pas leur place d'origine.

## Amendement 2026-12-13
Statut : proposé, issu de la revue d'architecture du 13 décembre 2026.
- Le Drive n'est pas une source de vérité (ADR 0016). La source est Git : le dépôt public pour la technique, le registre privé local pour le patrimoine.
- Le Drive reçoit un miroir généré, en lecture seule. Chaque page porte le commit source et la date de génération.
- On n'édite rien dans le Drive. Une correction se fait dans Git, et le miroir est régénéré. Le générateur est le seul écrivain du miroir (ADR 0017).


## Amendement D05 — fidélité d'ambition (2026-12-21)

**Statut : correction candidate sur branche de revue, sans promotion en production.**

L'arborescence V6 distingue trois OS fonctionnels de premier rang : Tech OS, Life OS et Business OS. Areas OS porte les domaines de vie transversaux, et non les départements d'entreprise. Un portefeuille d'activité reste rattaché à son domaine sans remplacer le canon Business OS. Les archives restent historiques. La documentation native de travail peut être rectifiée dans son emplacement canonique avec contrôle de version et relecture ; le miroir Git reste distinct du document source selon ADR-0016. Aucun déplacement ou doublon n'est requis pour créer des liens de navigation.
