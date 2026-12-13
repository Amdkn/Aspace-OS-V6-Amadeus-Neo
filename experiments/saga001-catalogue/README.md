# SAGA-001 · additive rehearsal

From this directory: `npm ci && npm test`. The isolated PostgreSQL 17.12 rehearsal uses a synthetic WorkGraph baseline and loopback only. No Supabase credentials or live writes. It applies the candidate, verifies 100 shared step templates and the Genesis links, rejects wrong-phase assignments and rollback over newer work, and compares the pre-existing missions, dependencies, receipts and events after apply, rollback and reapply.

This is not a deployed migration, live dispatch, finalized implementation contract for all steps, or throughput claim. Future production work must reconcile the specific baseline IDs and source digests before apply. No step association is guessed from an ordinal.

The private invoker view exposes 80 saga/phase rows to privileged rehearsal readers only. Its columns distinguish templates, assignments, unassigned missions and done missions with an existing receipt. A receipt or a mapped mission is not a completion verdict for a stage. Existing WorkGraph projection and API grants are untouched.
