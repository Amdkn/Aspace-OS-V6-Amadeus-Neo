# WF02 — Transactional receiver and WorkGraph projection
Status: candidate implementation; no production deployment.
Base: WF01 merge 89e99c97232f667ee4f5803d2316abfdf7e15e28 (PR #82).
## Implemented
- receiver.js: validate scoped CloudEvents-shaped batches; recompute event ids and batch digest; reject invented authors, invalid version representations, cross-scope events, duplicate ids. Membership must be independently resolved by the authenticated server, not claimed by sender.
- receiver_candidate.sql: private invoker-only atomic batch inbox, cursor and receipt; row lock; exact replay; reject page collisions, cursor cycles and event collisions. Does not replace registry snapshots or integrate the downstream canonical consumer yet. No grants/role/baseline provisioned.
- pg_receiver.js: parameterized transaction adapter; no acknowledgement before COMMIT; ambiguous transport outcome must retry the exact same batch.
- projection.js: keyed, complete-snapshot managed-tab planner; blocks schema drift, duplicate ids and missing existing ids. Emits explicit CellData stringValue rather than formulaValue. Does not modify Sheets; still requires exact live sheet id, authority, grid sizing, formula/header inspection, serialized writer and readback.
## Evidence
- Node v22.16.0 with real SHA-256: receiver.js 13/13 assertions. Reconstructed bytes confirmed Git blobs receiver 645ca7a6fff7d0397e0ebfa5dcf5f91a64b66a1f; test ae8c61e45cc87280330b3ee83edd858f0cb13ee3; core 71ed33fa2ee397ac45edb8960aac9aeb7977b6bf.
- Projection: 12/12 assertions in JS sandbox (synthetic).
- PG adapter: 4/4 assertions in JS sandbox with mock client.
- receiver_acceptance.sql: isolated rollback-only acceptance suite, authored but NOT executed. No local PostgreSQL executable, no existing Supabase development branches. No new branch created in Supabase, no DDL applied. No independent certification.
## Remaining
1. Replay candidate schemas and acceptance on isolated PostgreSQL 17 without new cost. Qualify role, RLS and per-root authorization; ensure server independently checks membership, including removed/moved subtrees. Handle page collision recovery by retrieving committed batch receipt, not overwriting it.
2. Bind changes to existing registry reconciliation (not by passing a delta as a complete manifest); implement durable downstream consumption and scope baseline anchoring. Recover Apps Script project sources and canonical V6 Sheets id. Existing V4/V5 workbook is not presumed canonical. DC Cloud still offline at inspection.
3. Integrate actual Google Drive -> authenticated server -> SQL -> registry -> Sheets readback, exercise concurrent writers and interruption. Do not claim compliance with full PROV or CloudEvents standards or ADR 0012 independent verdict until qualified.
No historical data, active triggers, production missions or permissions changed.
