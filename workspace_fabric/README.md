# Workspace Fabric WF01 — GENESIS IGNITION
Status: implemented candidate, sandbox-tested core, not deployed. This is not a new canonical registry.
## Reuse
- Canonical registry: registry/drive_workgraph_v2.sql and PR #55; existing functions registry_scan_start/accept/finish and reconcile_drive_registry remain authoritative for complete snapshots. A Drive changes page is NOT a complete snapshot. Never pass a delta to reconcile_drive_registry.
- Live schema: aspace_v6.asset/observation/asset_relation/graph_node/mission/mission_event/mission_receipt. Current mission id CHECK is ^V6-W(0[1-9]|10)-M[0-9]{2}$; retain identities. The existing workgraph_projection_v1 aggregates ten strategic fronts.
- Apps Script UI exposed existing triggers maintContinuity, onChangeContinuity, pollDriveManifestsAndDispatch. Do not overwrite or stop them. The code of the existing V6 Plomberie Workspace project has not been obtained. No canonical V6 Google Sheet ID established; legacy V4/V5 sheets are not presumed canonical.
## Files
- core.js: normalize scoped metadata into CloudEvents-shaped events, deterministic event identity, durable acknowledgement before cursor, reject header drift. No authorship inferred. Removal means unavailable, not proven deletion.
- apps_script_adapter.js: real Apps Script service API adapter; inject authorized classification and durable commit functions. No trigger setup or bootstrap. The scope resolver must handle prior membership, moved subtrees, revoked access and unknown ancestry without leaks. The receiver must validate scope and identity server-side and atomically persist all accepted events before acknowledging. No production RPC exists in this candidate. A baseline must be anchored to a valid start token and reconciled without missing concurrent changes; never silently reset a rejected token.
- schema_candidate.sql: additive private schema proposal, NOT in migrations. PROV-inspired typed relations on observations, temporal mission context, event staging inbox, candidate projection view. Not full W3C PROV compliance. Requires isolated PG17 migration/replay, privileges and semantic constraints review; no new grants. A metadata observation is not a content revision, authorship or approval proof. Current temporal non-overlap, authenticated actor resolution and ADR 0012 receipt extensions remain open.
- projection_manifest.json: logical headers; no live sheet bindings, no second canonical workbook. Missing decision mapping remains unmapped.
## Evidence on 2026-12-17
Node v22.16.0, local sandbox, SHA-256 via node:crypto.
`node workspace_fabric/test_core.js`: 22 assertions passed. Git blobs reconstructed and matched: core 71ed33fa2ee397ac45edb8960aac9aeb7977b6bf; tests c60750da3d5a982b5ebc90723cb4ba6538483a4b.
`node workspace_fabric/test_durable.js`: 4 assertions passed; process exited 86 after SQLite commit, state before restart {token:t1,events:1}; after restart {token:t2,events:1}. Blob f07cdf6fb900bd95ba8a66cf4c0e2f981cba4e8a. Node SQLite experimental; no concurrency or remote Supabase proof.
Read-only SQL on production: current projection baseline returned 31 rows, 31 distinct mission IDs, 31 intentionally unmapped in candidate (mapping not inferred). No DDL applied.
## Next promotion gates
1. Recover existing Apps Script source and canonical spreadsheet ID; reconcile manifest against actual headers, formulas, commands and writer ownership.
2. Sandbox PG17: additive schema, authorization, typed PROV constraints, durable scoped batch RPC + replay, cursor baseline and moved subtree handling.
3. Integrate worker behind existing authority; run isolated multi-agent Drive fixture and projection round trip with actual Apps Script and Supabase. Do not advance production cursors or create triggers before acceptance.
4. Independent ADR 0012 replay/review and cutover preserving registry scan fallback. No new secrets, costs, public grants, or modification of production missions in this PR.
Sources: https://www.w3.org/TR/prov-dm/ ; https://github.com/cloudevents/spec/tree/v1.0.2 ; https://developers.google.com/workspace/drive/api/reference/rest/v3/changes/list ; https://developers.google.com/apps-script/guides/triggers/installable .
