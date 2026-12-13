# ADR 0005 — Métadonnées YouTube par oEmbed, sans clé

Date : 2026-12-13 · Statut : adoptée · Mission : W05-M02

## Contexte
Les 36 387 vidéos de l'historique sont en base à partir du Takeout. L'API YouTube Data demande une clé. YouTube publie aussi oEmbed, une interface publique sans clé qui rend le titre, la chaîne et la vignette d'une vidéo, et répond « introuvable » pour une vidéo retirée ou privée.

## Décision
- L'enrichissement passe par oEmbed, depuis le poste, à débit modéré, avec reprise.
- Chaque réponse devient une observation datée (titre, chaîne, disponibilité) avec l'empreinte de la réponse.
- La durée et les statistiques, qu'oEmbed ne donne pas, sont notées comme limite dans la couverture, pas inventées.
- `refresh_youtube_api.py` garde son mode API pour le jour où une clé existe ; il n'est pas un prérequis.

## Conséquences
- W05-M02 se ferme sans clé, avec la limite écrite.
- Une vidéo retirée depuis le Takeout est détectée.
