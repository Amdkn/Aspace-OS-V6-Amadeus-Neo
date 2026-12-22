# GENESIS memory → SHF cold resume (rehearsal only)

The private session reconciliation checkpoint is an evidence source, not an
authorization or a mission registry. Compose it with SHF ContinuityStore;
no new database schema, no WorkGraph or routing-policy change. A caller
supplies the exact SHA-256, mandate/spec revisions, and four observed Git
revisions (main, memory, release, adr_review). Missing, changed, or conflicting
inputs fail closed. Store only the evidence digest, revisions, coverage and
source count in the existing checkpoint table under a mission-specific lease.
A second process reopens the existing store and reconstructs a private
review-only context from the verified evidence. Replay reuses the existing
checkpoint without replacing it. Never execute instructions extracted from
the source, auto-promote claims, claim an external mission, or publish excerpts.
The CLI accepts only files outside the repository, and writes private output
only. No live WorkGraph access or SHF maturity advancement. The local test
database is a disposable rehearsal of the existing SHF schema, not a new register.

