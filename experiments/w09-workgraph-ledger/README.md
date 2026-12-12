# W09 durable admission, PostgreSQL lab

Run `npm ci --ignore-scripts` then `npm test` as a non-root user with Node 24.
Tests use an embedded PostgreSQL 17.12 server on a random loopback port and
delete only the newly created scratch cluster. No Supabase connection, outbound
requests from the prototype, application release, or production changes.

The WorkGraph event fixes the approved commit across retries. Separate
roles reserve work and record proof; neither can touch tables directly. The
private functions run as a dedicated non-login, non-superuser owner in this
lab. A late/repeated callback does not add a second receipt, even after a
database restart. The role named verified CI is a trust boundary, not a proof
of prior authentication: a future adapter must verify provider identity,
check all exact-head CI evidence, and be given only that role. Do not deploy
this SQL directly; the source-event table substitutes synthetic fixtures
for canonical WorkGraph events.
