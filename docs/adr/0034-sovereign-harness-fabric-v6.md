# ADR 0034 — Sovereign Harness Fabric (SHF) & Recursive Dark Factory (4 + 4 + 2 + 1)

Date : 2026-12-21 · Statut : Proposée · Mandat : GENESIS-SHF-001

## Contexte
Les fondations V6 disposent déjà du Control Plane WorkGraph (`aa58b4ff`), du journal en ajout seul (`journal/ledger.py`), du routeur souverain `NEO-R04` (`neo/r04/`), de la porte GO (`governance/go_gate.py`) et du pont machine AMF (`Aspace_OS_V3@207c7885`). Traiter Chrome comme le centre du problème constitue une régression stratégique : une panne de navigateur ne doit pas paralyser AMADEUS NEO.

## Décision
Converger onze fondations complémentaires dans une architecture unique **`4 + 4 + 2 + 1`** sans créer ni deuxième WorkGraph ni fork supplémentaire :

1. **4 moteurs Factory** (assimilés dans `shf/`, versions et licences épinglées dans `registry/shf_foundations_v6.json`) :
   - `council` (`e254e9cb`, MIT) -> `shf/council.py`
   - `cloudroom` (`185ce79c`, Apache-2.0) -> `shf/continuity.py`
   - `marshal-factory-v2` (`641b310a`, MIT) -> `shf/marshal.py`
   - `codeden` (`edf40d52`, MIT) -> `shf/ambition_scout.py`
2. **4 modalités Harness** (exposées comme plugins AMF dans `10_Tech_OS/machine_fabric/gateway/plugins/`) :
   - `CLI-Anything` (`34f51953`) -> `cli_anything_plugin.py`
   - `agent-browser` (`f88c40b7`) -> `agent_browser_plugin.py`
   - `agent-desktop` (`54855b62`) -> `agent_desktop_plugin.py`
   - `api-anything` (`3372d365`) -> `api_anything_plugin.py` (catalogue local privé, zéro partage externe, denylist sur API privées ChatGPT/Claude/Gemini)
3. **2 liaisons** :
   - `AMF Machine Fabric` + `Polymorphic Capability Router` (`capability_router.py`)
   - `Codex-ChatGPT-Web` évolué en `Model & Session Broker` multimodèle sans fallback silencieux vers Electron en mode `elephant`
4. **1 Control Plane** : `WorkGraph V6` (inchangé comme source canonique).

## Invariants
- Aucun fallback silencieux vers Electron ni changement silencieux de mode (`elephant`/`goldfish`/`sandbox`).
- Un refus légitime n'est jamais contourné par un transport alternatif.
- Un effet en vol interrompu reste en `EFFECT_UNKNOWN` jusqu'à réconciliation (`CONFIRMED`, `ABSENT_PROVEN`, `PARTIAL`, `EFFECT_UNKNOWN`).
- La présence du texte d'un prompt ne prouve jamais son exécution complète.
- Toute réparation `antifragility` exige un test de régression vert et un reçu SHA-256 avant promotion au registre.
- Les couloirs de recherche post-LLM (`JEPA`, world models, trajectoires, `NEO-R04` sep-CMA-ES) restent actifs et indépendants.

## Conséquences
- Aucune règle bloquante `G1–G6` de `governance/go_rules.json` n'est affaiblie.
- Statut `Proposée` : la ratification demeure prérogative S0 d'Amadeus.
