# W03 · Patrimoine numérique

- `collectors/collect.py fetch --out /chemin/privé/DATE.json` lit GitHub, Vercel et Supabase (jetons en lecture seule dans l'environnement) ; `sql` produit un SQL idempotent, en ajout seul, pour `aspace_v6.asset`, `observation` et `coverage`.
- Identité : `asset:` + sha256 du JSON `[provider, scope, native_id]`, la règle des deux actifs déjà en production.
- `tests/rehearse.sh` rejoue STAP-001 puis le SQL deux fois en rôle `aspace_v6_writer` et vérifie : nombre par source égal au relevé, provenance https pour chaque actif, aucune couverture `complete` auto-certifiée.
- Public pour la technologie, privé pour le patrimoine : les relevés réels (noms de dépôts privés, identifiants de projets) ne sont jamais versionnés ici. Ils restent dans le registre privé d'Amadeus ; la CI rejoue un relevé synthétique (`tests/fixture_snapshot.json`).
- L'écriture en production passe par le lot de GO d'Amadeus.

## W06-M01 — Passeports STAP

`estate/stap/candidates_w06.json` nomme les 5 candidats (claude-video, GLiNER, GigaToken, Engram, DSpark) avec leur dépôt d'origine, leur licence, leur mode et leur niveau. `estate/stap/passports.py` en tire un SQL idempotent : actif, observation, passeport (niveau actuel L0, cible L2) et la prochaine épreuve sous forme de nœud `capability` proposé. `estate/tests/rehearse_passports.sh` vérifie que chaque candidat a un passeport avec niveau, source et prochaine épreuve.

## W04-M02 — générations précédentes rattachées à V6

`estate/generations/link_generations.py` lit un relevé W03 et relie à V6 chaque dépôt dont le nom porte
une génération explicite (V3, V4, V4.1, V5) par `previous_generation_of` (observé), et chaque autre dépôt
de la famille aspace sans version par `generation_candidate_of` (hypothèse, à confirmer par Amadeus).
Un actif d'un autre fournisseur (dossier d'export Drive) n'est relié que si le relevé lui donne une génération explicite
(`"generation": "V4.2"`), en `previous_generation_of` observé.
Répétition : `estate/tests/rehearse_generations.sh`.

## W02-M03 — graphes knowledge, capability, authority, evidence

`estate/ontology/graphs.py` crée pour chaque entrée un nœud de graphe rattaché à un actif et une relation
avec provenance. Les faits techniques publics de V6 sont dans `estate/ontology/graphs_w02_public.json`
(ruleset de main, preuve CI STAP-001, file durable). Les entrées knowledge issues de Notion restent dans
le registre privé. Répétition : `estate/tests/rehearse_graphs.sh`.

`estate/ontology/graphs_sources.py` (bibliothèque standard, `python3 -I`) tire les quatre graphes des fichiers
d'un dépôt Git lus à un commit figé, sans saisie : knowledge depuis `docs/adr/` (`supersedes`, `amends`,
`applies_to` une mission), capability depuis `estate/stap/candidates*.json` (`stap_candidate_of`), authority
depuis le bloc `permissions:` de chaque workflow (`token_can_read`, `token_can_write`, …) et le relevé du
ruleset (`governs`), evidence depuis les commits dont le titre nomme une mission (`evidences`, statut
`hypothesis` : preuve candidate, pas reçu jugé). Le `source_ref` de chaque nœud et relation est un permalien
GitHub au commit ; une observation porte ce même `source_ref` et le SHA-256 des octets lus. Aucune migration
nouvelle. `--out` reçoit le chemin du SQL ; le SQL réel va dans le registre privé.
Répétition : `estate/tests/rehearse_graphs_sources.sh [base]` (dépôt synthétique `tests/fixture_graphs`, ou
`W02_SQL=…` pour un SQL donné) : toutes les migrations, SQL appliqué deux fois en `aspace_v6_writer`, puis
`tests/graphs_sources_test.sql` qui affiche `OK W02-M03-GRAPHS`. `rehearse_graphs.sh` l'appelle en CI.

## W07-M01 — Sovereignty Benchmark

`estate/benchmark/questions.json` : 24 questions vérifiables par exécution SQL sur une réplique locale
(`estate/benchmark/replay.sh`), aucun modèle de langage. `estate/benchmark/run.py` publie un score daté
(JSON), repris dans le résumé du workflow `Sovereignty Benchmark`, qui tourne aussi chaque lundi.

## W05-M01 conversations and W05-M02 YouTube history

- `conversations/ingest_gemini_takeout.py`: one row per exported Gemini exchange (time, source, SHA-256 of the
  exchange block), grouped by Gemini session; fails on a duplicate exchange number or a monthly total that
  differs from the file's own declared total.
- `conversations/ingest_chatgpt_extraction.py`: one row per extracted ChatGPT conversation (native id from its URL,
  extraction date, SHA-256 of the transcript); fails on a missing URL, a repeated id or a count that differs
  from the manifest. Conversations seen only by title, and a native export that has not arrived, go into the
  coverage limitation.
- `conversations/ingest_youtube_history.py`: one metadata row per unique video of the watch history, and a
  justified status for every entry without a video (removed or private, ad redirect, community post,
  external link); an unclassified entry fails the run.
- `conversations/refresh_youtube_api.py`: live check through the YouTube Data API v3, 50 ids per call.
- `conversations/refresh_youtube_oembed.py` (ADR 0005): the keyless path, through public YouTube oEmbed, 4 requests per second at most, resumable through a state file, `--chunk N` for batch loading; `oembed_available` (title · channel) or `oembed_unavailable` (removed, private or not embeddable). Limit: oEmbed gives no duration and no statistics. Rehearsed in `tests/rehearse.sh` on `tests/fixture_youtube_oembed/`.
- Only ids, dates, counts and digests reach the SQL. The real exports and the generated SQL stay in the
  owner's private registry; this repository holds synthetic fixtures only
  (`tests/fixture_gemini/`, `tests/fixture_chatgpt/`, `tests/fixture_youtube.csv`, `tests/fixture_youtube_api/`).
- Rehearsals: `tests/rehearse_gemini_takeout.sh`, `tests/rehearse_chatgpt_extraction.sh`,
  `tests/rehearse_youtube_history.sh` (applied twice as `aspace_v6_writer`).

## W06-M02 — passeport L0 → L2 par épreuve reproductible

`supabase/migrations/20261213020000_stap_s0_level_transition.sql` est la transition S0 prévue par stap001 : table `stap_level_transition` (révision figée, lot autorisé, deux empreintes, preuve https), garde qui interdit tout changement de niveau hors `public.v6_promote_passport`, et promotion seulement si les deux passages ont la même empreinte et sans dépasser la cible. `estate/stap/trial.py` rejoue une épreuve deux fois dans des dossiers vides et n'émet la transition que si les sorties sont identiques. Répétition : `estate/tests/rehearse_passport_promotion.sh` (lot synthétique). L'épreuve réelle d'un candidat se fait sur un lot que le propriétaire autorise.

Première épreuve réelle : `estate/stap/trial_gigatoken.py` compare jeton par jeton GigaToken (révision amont figée, compilée depuis le clone) et `tokenizers` de Hugging Face, chargés depuis le même `tokenizer.json` GPT-2 fourni par l'amont, sur des fichiers lus par `git show RÉVISION:chemin`. Seuls le manifeste du lot, l'empreinte des jetons de chaque document et le verdict de parité entrent dans l'empreinte ; le débit va sur stderr (et `--metrics`), et le code de sortie vaut 3 au premier jeton différent.

## W05-M03 — chaîne de traitement sans retraitement

`estate/chain/chain.py` passe un lot par des étapes (segment, mots-clés, étiquettes) dont chaque sortie est rangée sous sha256(étape, modèle, version, entrée). Changer le modèle d'une étape ne refait que cette étape et les suivantes ; le débit de chaque étape est ajouté à un journal JSONL. Les modèles fournis sont locaux et déterministes ; un vrai modèle se branche sous un autre nom. Répétition : `estate/tests/rehearse_chain.sh` (lot synthétique `estate/tests/fixture_chain`).

Chaîne transcription et extraction (`estate/chain/transcription/`, bibliothèque standard, `python3 -I`) :

- Trois étapes : (a) `obtain` lit les sous-titres WebVTT quand le lot consigne leur autorisation (`authorization.basis`), sinon passe l'audio à l'ASR ; un élément sans autorisation ni audio est écarté avec son motif. (b) `normalize` nettoie (balises, entités HTML, NFC) et découpe en phrases. (c) `entities` extrait les entités avec leurs décalages dans le texte normalisé.
- Clé de cache : sha256(empreinte de l'entrée, étape, version d'étape, modèle, version du modèle, paramètres) ; l'entrée de (b) et (c) est l'empreinte de la sortie précédente. Changer le modèle de (c) relit (a) et (b) du cache. Une entrée altérée est recalculée. Chaque passage écrit un manifeste JSONL (clés, succès et échecs de cache, durées, débit par étape en éléments/s et caractères/s).
- Adaptateurs (`adapters.py`) : `whisperx` et `gliner2` sont les vrais modèles, chargés seulement si paquet et poids sont présents ; sinon la chaîne refuse avant tout calcul, sans repli silencieux. GLiNER2 reste au niveau hypothèse (licence des poids non confirmée, passeport W06-M01) et refuse de tourner sans `trial_only`. Les remplaçants déclarés (`standin-asr-embedded-reference`, `standin-ner-capitalized`, `standin-ner-gazetteer`) servent à prouver le rejeu, pas à mesurer les vrais modèles.
- Configurations : `model_a.json`, `model_b.json` (seule l'étape (c) change), `real_trial.json` (vrais modèles, non exécutée ici).
- Répétition : `estate/tests/rehearse_transcription_chain.sh [PREUVE.json]` (lot synthétique `estate/tests/fixture_transcription`) ; preuve du 2026-12-13 : `estate/chain/results/2026-12-13-w05-m03-run.json`.

## W07-M02 — test 16, substitution d'intelligence

`estate/benchmark/substitution.py` compare deux bras sur les questions du Sovereignty Benchmark, jugés par comparaison exacte : le traitement (Neo avec l'ontologie V6, réponses SQL de `run.py`) et le contrôle (un modèle frontière qui reçoit la question seule). Le rapport donne les deux scores, l'écart en points, le tableau des concordances et la part des gains qui portent sur des faits du patrimoine. Le contrôle se lance en direct avec `V6_CONTROL_ENDPOINT`, `V6_CONTROL_MODEL` et `V6_CONTROL_KEY`, ou depuis des réponses enregistrées. La répétition `estate/tests/rehearse_substitution.sh` utilise un contrôle synthétique étiqueté comme tel ; ce n'est pas une mesure.

## W04-M01 — index SHA-256 du disque

`estate/collectors/disk_index.py` (bibliothèque standard, Windows compris) parcourt une ou plusieurs racines, calcule le SHA-256 de chaque fichier et écrit trois sorties : l'index privé avec les chemins réels, qui reste sur la machine ; le SQL `asset` où chaque fichier n'est identifié que par l'empreinte de son chemin, avec taille, date, extension et SHA-256 du contenu ; le manifeste avec l'empreinte racine de l'index trié. Aucun nom de fichier ne quitte la machine. Répétition : `estate/tests/rehearse_disk_index.sh`.

Générations précédentes (V3, V4, V4.1, V5, Archive sur GitHub ; exports « A'Space V4.x / V5 » sur Drive) : `--label github:V5` rend l'identité d'un fichier indépendante de l'endroit où le dépôt est cloné (empreinte de « étiquette/chemin relatif ») et le manifeste ajoute `content_root_sha256`, qu'un nouveau clone de la même révision redonne ; `--exclude-name .git` ignore un dossier à toute profondeur, et `--exclude` compare dossier par dossier (exclure `.git` n'exclut plus `.github`). `collectors/drive_listing.py` transforme les métadonnées Drive (jamais le contenu) en une liste que `disk_index.py --listing` indexe ; sans somme SHA-256 fournie par Drive, l'empreinte d'observation est dérivée des métadonnées et son genre est écrit (`digest_kind`). Fixture synthétique : `tests/fixture_drive/`. Les index réels restent dans le registre privé.
