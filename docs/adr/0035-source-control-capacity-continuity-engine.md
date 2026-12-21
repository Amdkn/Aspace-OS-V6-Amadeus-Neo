# ADR 0035 — Source Control & Capacity Continuity Engine (Scion-Inspired · C0–C8)

Date : 2026-12-21 · Statut : Proposée

## Contexte
Un agent qui implémente et teste une capacité dans un worktree isolé ou une session éphémère sans l'intégrer ni la rendre découvrable et récupérable n'a pas augmenté l'autonomie d'AMADEUS : il n'a produit qu'un actif potentiel. Les principes rapportés par Anthropic pour Scion (*Redesigning source control at Anthropic*, octobre 2026) montrent que le débit agentique impose de rendre les changements immédiatement disponibles, de découpler leur création du déplacement des références et de déplacer une partie des vérifications après fusion et avant déploiement. Notre doctrine reste toutefois strictement **local-first** sur Git et GitHub : nous assimilons le paradigme, pas l'infrastructure monorepo server-centric de Scion.

## Décision
Installer le cinquième moteur **`Source Control & Capacity Continuity Engine`** dans `shf/capacity_continuity.py`, adossé aux composants existants (`shf/continuity.py`, `shf/marshal.py`, `governance/go_gate.py`, `governance/fleet.json`, `fleet/gh.py`, `journal/ledger.py`, `registry/shf_foundations_v6.json`) — sans créer de second WorkGraph, de fork supplémentaire ni de nouveau registre.

1. **Protocole obligatoire** :
   `ISSUE FIRST -> COMMIT FIRST -> PUSH FIRST -> PR FIRST -> MERGE EARLY -> POST-MERGE VERIFY -> DEPLOY LAST` (et `RECOVERY FIRST` à chaque reprise).
2. **Séparation stricte sauvegarde locale vs distante vs fusion vs production** :
   - `LOCAL_SAVED` : commit local durable et empreinté.
   - `SYNC_QUEUED_OFFLINE` : opération en file persistante `sc_sync_outbox` en cas de coupure réseau/API.
   - `REMOTE_VERIFIED` : SHA distant effectivement confirmé par `git ls-remote`.
   - `INTEGRATION_TARGET` (`release/*`, `canary/*`, `integration/*`) : cible de fusion précoce sans activation production.
   - `PRINCIPAL_BRANCH` (`main`, `aspace-v5-native`) : exige une autorisation S0 vérifiable et signée ; `may_auto_merge: true` ne suffit jamais lorsqu'une autorisation humaine est réservée.
3. **Échelle de maturité `C0–C8` (comptabilisation des capacités acquises à partir de `C7`)** :
   - `C0` découverte · `C1` spécifiée · `C2` implémentée · `C3` testée · `C4` sauvegardée et publiée (`REMOTE_VERIFIED`) · `C5` intégrée et vérifiée post-fusion · `C6` invocable par AMADEUS · `C7` récupérable et ré-invocable après interruption depuis un processus indépendant · `C8` maintenue avec test de régression et leçon antifragile.
   - Toute capacité déclarée `C6–C8` dont l'invocation réelle échoue est immédiatement déclassée à `C3` (`DEMOTED_UNINVOCABLE`).
4. **Antifragilité & réconciliation** :
   - Baux écrivains (`fence_seq` monotone) empêchant tout écrasement concurrent.
   - Garde anti-secrets/fichiers runtime interdits avant staging (`.env*`, cookies, bases SQLite, clés privées, jetons).
   - Détection de mouvement concurrent de la cible de fusion et réconciliation non destructive (`--no-ff`, zéro force-push).
   - Attribution de régression post-fusion par provenance de changeset, `git revert --no-edit` et re-vérification.
   - Anti-tampering : l'admissibilité à la fusion est toujours recalculée au moment de l'intégration, jamais lue aveuglément depuis SQLite.

## Conséquences
- Aucune règle bloquante `G1–G6` de `governance/go_rules.json` n'est affaiblie ; cette ADR reste en statut `Proposée` (ratification S0 d'Amadeus requise).
- Références associées : ADR 0010, ADR 0017, ADR 0019, ADR 0020, ADR 0028, ADR 0030, ADR 0031, ADR 0034.
- Source de paradigme : Anthropic, *Redesigning source control at Anthropic* (octobre 2026).
