# ADR 0025 — Carte des thèmes YouTube : taxonomie publique, titres privés, liens en hypothèse

Date : 2026-12-14 · Statut : adoptée (mission d'Amadeus du 14 décembre 2026)

## Contexte
Amadeus demande de développer son historique YouTube sur trois thèmes : création de mondes 3D, animation et IA, pour nourrir V6, Madinat A'Space et la MAS Art Bible. W05-M02 a déjà versé l'historique au registre (une ligne par vidéo, sans titre ni chaîne). Le dépôt est public : les titres, les chaînes et le détail de l'historique ne doivent pas y entrer (ADR 0006, 0012, 0016).

## Décision
- La taxonomie est un actif public et versionné : `youtube-themes.v1`, cinq thèmes (3D, ANIM, IA, CITE pour Madinat, BIZ) et 25 sous-thèmes, dans `estate/conversations/youtube_themes.py`.
- Le classement tourne en local sur les titres ; le SQL produit ne contient que des identifiants. Chaque sous-thème devient un actif `theme` du registre ; chaque vidéo reçoit une relation `about_theme` au statut `hypothesis`, parce qu'un mot-clé dans un titre est un indice, pas un verdict.
- La carte détaillée (titres, chaînes, chemins d'apprentissage) reste privée, dans le Drive d'Amadeus « Aspace OS V6 - Amadeus Neo ».
- Changer la taxonomie crée `youtube-themes.v2` ; les relations de v1 restent lisibles et comparables.

## Conséquences
- Madinat et la MAS Art Bible peuvent interroger le registre par thème (« quelles vidéos IA × 3D ») sans qu'un titre sorte.
- La carte montre un manque autant qu'un acquis : elle sert à choisir ce qu'il faut apprendre ensuite, pas seulement à résumer.
- Actif renforcé : Memory Fabric (ADR 0018). Preuve : `estate/tests/rehearse_youtube_themes.sh` (rejeu deux fois, aucun titre dans le SQL, aucune relation orpheline).
