# W03 · Patrimoine numérique

- `collectors/collect.py fetch --out /chemin/privé/DATE.json` lit GitHub, Vercel et Supabase (jetons en lecture seule dans l'environnement) ; `sql` produit un SQL idempotent, en ajout seul, pour `aspace_v6.asset`, `observation` et `coverage`.
- Identité : `asset:` + sha256 du JSON `[provider, scope, native_id]`, la règle des deux actifs déjà en production.
- `tests/rehearse.sh` rejoue STAP-001 puis le SQL deux fois en rôle `aspace_v6_writer` et vérifie : nombre par source égal au relevé, provenance https pour chaque actif, aucune couverture `complete` auto-certifiée.
- Public pour la technologie, privé pour le patrimoine : les relevés réels (noms de dépôts privés, identifiants de projets) ne sont jamais versionnés ici. Ils restent dans le registre privé d'Amadeus ; la CI rejoue un relevé synthétique (`tests/fixture_snapshot.json`).
- L'écriture en production passe par le lot de GO d'Amadeus.

## W06-M01 — Passeports STAP

`estate/stap/candidates_w06.json` nomme les 5 candidats (claude-video, GLiNER, GigaToken, Engram, DSpark) avec leur dépôt d'origine, leur licence, leur mode et leur niveau. `estate/stap/passports.py` en tire un SQL idempotent : actif, observation, passeport (niveau actuel L0, cible L2) et la prochaine épreuve sous forme de nœud `capability` proposé. `estate/tests/rehearse_passports.sh` vérifie que chaque candidat a un passeport avec niveau, source et prochaine épreuve.
