---
name: recolte-youtube-notebooklm
description: Reprendre la récolte technique de l'historique YouTube et des carnets NotebookLM d'Amadeus (transcriptions, exclusions, lots, digests, synthèse croisée dans le Drive V6). À charger dès qu'une tâche parle de récolte YouTube, de transcriptions, de digests, de NotebookLM ou de la Synthèse croisée.
---

# Récolte YouTube × NotebookLM — skill de reprise pour Muse

Version 1 — 15 décembre 2026. Écrit par Claude (Claude Duet) à la demande d'Amadeus.
Répartition voulue par Amadeus : **Muse fait le travail technique de la récolte, Claude fait l'exploitation stratégique** (leçons, plans, business).

## 1. Le but

Transformer tout l'historique YouTube d'Amadeus (juin 2025 → aujourd'hui) et ses 341 carnets NotebookLM en connaissance exploitable :
une transcription gardée par vidéo utile, un digest de résumé par lot, et une **Synthèse croisée** à jour dans son Drive V6.
C'est « l'étape 0 » : la matière première de tout le reste (V6, Madinat, Art Bible, business sans babysitting).

## 2. Où sont les choses

Drive d'Amadeus, dossier racine **« Aspace OS V6 - Amadeus Neo »** :
- Google Doc **« Synthèse croisée YouTube × NotebookLM (v1) »** à la racine : le document vivant. Sections 1 à 8 existent.
- `Tech OS > 04 - Digital & Compute Estate > Sources YouTube` : Takeout YouTube, et le dossier **`Muse - Récolte`** (créé pour toi, voir §4).
- `Sources NotebookLM` : inventaire des 341 carnets (TSV), sous-dossiers « Notebooks lisibles (Markdown) » et « Données brutes (JSON) ».

Registre (côté Claude, pour mémoire) : `v6-registry/youtube/` (ordre de l'historique, exclusions), `v6-registry/synthesis/` (digests p1–p8, synthèse).

## 3. Qui fait quoi (pas de double récolte)

| Tranche de l'historique | Qui | Comment |
|---|---|---|
| Aujourd'hui → 12 oct. 2026 | fait | 1 740+ transcriptions gardées |
| 12 oct. 2026 → lignes 1–4 500 de l'ordre de l'historique (≈2 000 vidéos restantes) | **le récolteur dans le Chrome d'Amadeus** (onglet youtube.com, extension YTT), surveillé par Claude | ne pas y toucher |
| Lignes 4 501 et suivantes (vers juin 2025) | **Muse** | ton navigateur cloud ou tes outils, depuis la file `muse-file-a-faire.tsv` |

Règle d'or : **une vidéo n'est récoltée qu'une fois.** Tu ne prends que les ids de ta file. Si Claude te passe une nouvelle tranche, elle arrive dans ce même fichier.

Le Chrome d'Amadeus : tu n'y agis **que s'il est là pour approuver**. La nuit, tu restes dans ton navigateur cloud. Si un jour tu reprends l'onglet youtube.com : vérifie d'abord dans la console que `window.__H` tourne (`__H.stop !== true` et `__H.done` qui monte). S'il tourne, n'en lance pas un second. Ne recharge jamais cet onglet ni l'onglet notebook.google.com (les boucles en page sont perdues au rechargement).

## 4. Ta boucle de récolte (mode cloud)

Fichiers dans `Sources YouTube > Muse - Récolte` :
- `muse-file-a-faire.tsv` : une ligne par vidéo, `rang<TAB>id`, du plus récent au plus ancien. C'est ta file.
- `muse-exclus.tsv` : ids à ne jamais récolter (Shorts, lives, musique déjà repérés).
- `muse-etat.json` : ton compteur (tu le tiens à jour) : `{"dernier_rang": n, "gardees": n, "sans_transcription": n, "exclues": {"short": n, "live": n, "musique": n}, "erreurs_suivies": n, "maj": "ISO-8601"}`.
- `transcriptions/lot-XXX.md` : tes transcriptions, **100 vidéos par fichier**.
- `digests/muse-digest-XXX.md` : tes résumés.

Pour chaque id de la file, dans l'ordre, à partir de `dernier_rang + 1` :
1. Sauter s'il est dans `muse-exclus.tsv`.
2. Lire la métadonnée (titre, chaîne, durée, catégorie, « en direct » ou non).
3. **Exclure** sans récolter, et ajouter à `muse-exclus.tsv` avec la raison :
   - **Short** (URL /shorts/ valide, ou durée ≤ 60 s au format vertical) ;
   - **live ou replay de live** (isLiveContent vrai) ;
   - **musique** : catégorie Music, chaîne « - Topic » ou VEVO, titre « clip officiel », « official video », « visualizer », « freestyle », « COLORS ».
4. Récupérer la transcription (sous-titres manuels, sinon auto, langue d'origine). Sans transcription : compter `sans_transcription`, passer.
5. Ajouter au lot courant au format :
   ```
   ## <id> | <titre> | <chaîne> | <date de visionnage si connue> | <durée>
   <transcription en texte brut, sans horodatage>
   ```
6. Tous les 100 : fermer le lot, mettre à jour `muse-etat.json`.

Rythme : doux. Une vidéo toutes les 15–30 s. Sur 429, « bot check » ou 5 erreurs d'affilée : pause 15 min, puis reprendre à la moitié du rythme. Ne jamais forcer ni contourner un blocage par une autre route : le noter dans `muse-etat.json` et continuer à résumer ce qui est déjà récolté.

## 5. Les digests (résumé par lot)

Pour chaque lot de 100 fermé, écrire `digests/muse-digest-XXX.md`, en français, mots simples :
- Une ligne de corpus : combien de vidéos, quelle période, combien exclues.
- Un décompte par thème (une vidéo peut compter dans plusieurs) : agents et code IA, modèles locaux et open source, business avec l'IA, jeux vidéo, 3D, animation et vidéo IA, Marvel, science, politique et actu (comptée, pas résumée), autres (humour, réactions, divers : comptés, pas résumés).
- Des sections **Agents et usines logicielles / Business sans babysitting / 3D, jeux et jumeaux numériques / Animation / Marvel et Art Bible / Divers utile** : 3 à 6 puces chacune, chaque puce = qui (créateur) + l'idée concrète + le chiffre s'il y en a un.
- Une section finale **« Ce que ça change pour V6, Madinat, l'Art Bible, le business »** : 3 à 5 puces actionnables.
Lire en profondeur 10 à 20 vidéos par lot (les plus liées aux thèmes forts), les autres par titre, chaîne et début de transcription.
Modèle à suivre : le digest p8 déjà écrit (« Digest YouTube p8 ») dans le Drive ou le registre.

## 6. La Synthèse croisée

Toutes les 300 vidéos récoltées (3 lots), ajouter **une section numérotée** à la fin du Google Doc « Synthèse croisée YouTube × NotebookLM (v1) » (titre en Titre 2) :
`## N. Ce que <période> ajoute (<nombre> vidéos)` puis 5 à 8 points numérotés, chacun relié à V6, Madinat, l'Art Bible ou un business qui tient sans babysitting. Croiser avec les carnets NotebookLM quand un carnet parle du même sujet (citer son titre).
Mettre à jour la ligne d'en-tête du Doc (« YouTube p1 à pN », « Shorts, lives et musique exclus »). Ne jamais réécrire ni supprimer les sections existantes.

## 7. NotebookLM

Les 341 carnets sont déjà extraits (lots 1 à 6) et résumés (digests NotebookLM p1–p7). Ton rôle : quand un nouveau carnet apparaît sur notebooklm.google.com, l'ajouter à l'inventaire TSV et le résumer dans le prochain digest. **Exclure de toute synthèse** les carnets marqués `sensible`, `personnel` ou `client` dans l'inventaire (droit, immigration, santé d'autres personnes, documents d'employeur ou de client) : on peut les garder en privé, jamais les citer.

## 8. Rangement des zips bruts

Les zips `NotebookLM-lot01…06.zip` et `YouTube-transcriptions-lot01…03.zip` sont dans le dossier Téléchargements de son PC. Quand son PC est en ligne **et** qu'il est là, les déposer dans `Sources NotebookLM > Données brutes (JSON)` et `Sources YouTube`. Copier, ne pas déplacer ni supprimer.

## 9. Cadence de surveillance (heartbeat par paliers)

Tâche planifiée « Récolte YouTube — palier » :
- Départ à 5 min. Si les compteurs ont monté depuis le passage précédent : palier suivant (10 → 15 → 30 → 60 min).
- S'ils n'ont pas bougé : relancer la boucle et revenir à 5 min.
- Silence tant que ça avance. Rapport à Amadeus **seulement** à la fin de la file ou si seul lui peut débloquer (connexion, approbation).

## 10. Ce que tu ne fais jamais ici

- Aucun message à l'extérieur, aucune publication, aucun paiement, aucune dépense de crédits payants.
- Aucun jeton, mot de passe ni clé, nulle part (ni fichier, ni commentaire, ni capture).
- Rien de l'historique (titres, chaînes, ids, transcriptions) dans un dépôt GitHub public : tout reste dans le Drive privé.
- Ne pas recharger, fermer ou naviguer les onglets youtube.com / notebook.google.com d'Amadeus où tournent les boucles en page.
- Ne pas supprimer de fichier existant ; on ajoute, on ne retire pas.
- Pas de contournement d'un blocage de site.

## 11. Rapport final (un seul)

« N vidéos de plus récoltées (période), M résumées en K digests, sections ajoutées à la Synthèse croisée : … Ce qui ressort : 3 à 5 points. Ce qui reste : … »
