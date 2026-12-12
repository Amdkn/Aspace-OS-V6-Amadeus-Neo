# W09: durable verification prototype

This isolated Lab exercises Vercel's Workflow SDK using its in-process Local World. It checks an exact-head CI evidence fixture, retries one simulated temporary failure, and returns a deterministic no-effect receipt. It is not a release authority and contains no HTTP endpoint, GitHub credential, merge call, Supabase connection, or production trigger. Inputs are fixtures, not authenticated provider receipts.

Run npm ci and npm test from this directory (Node 24). One test asserts a genuine second Workflow step attempt; the others fail closed on missing authority or mismatched CI. Equal receipt digests do not imply exactly-once execution: Supabase must still reserve admission by the source event and exact revision, then deduplicate any destination effect by that same business key.

Before any hosted canary, verify the team's usage cap, introduce a preview-only trigger and a read-only authenticated adapter, and prove resume and readback at the provider. Do not attach this experiment to the production project's dispatch path.

The follow-up also exercises the SDK's atomic start hook with a one-hour
reservation tied to V6 repository, source event and exact commit. Tests cover
concurrent admission, stale and early callbacks, timeout, and duplicate
callbacks after completion. The reservation is bounded; production dedupe
must still use the canonical WorkGraph event ledger beyond that window.
The token routes messages and is not authentication. No callback endpoint
or remote deployment is provided by this experiment.
