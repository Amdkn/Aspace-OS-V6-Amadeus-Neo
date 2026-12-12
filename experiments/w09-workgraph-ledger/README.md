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

### Pinned upstream PGMQ boundary

Supply a checkout of PGMQ v1.5.1, commit `7fd411d8ffd53b5313039f59167124c861d46430`. The test verifies the exact SQL digest before loading the upstream standalone SQL into disposable PostgreSQL 17; it never fetches it, installs on Supabase, or invokes a remote worker.

```sh
W09_PGMQ_SQL=/absolute/path/to/pgmq-extension/sql/pgmq.sql node --test native-queue.test.mjs
```

The test exercises real send, visibility-read and archive, rollback, replay, and the handoff from consumed canonical events to one reservation. It rejects unbound queue messages and excludes held and stale missions. No worker launch or done status comes from consumption alone. This is not the hosted scheduler, platform-specific extension wrapper, or production dispatch.

Set `W09_VERIFY_PUBLIC_CI=1` with the same test to consume the pinned public
SAGA projection rehearsal run without dispatching or modifying GitHub.
Only that actual proof closes the disposable verification-only mission;
a second finalize performs no writes. This is not a live mission closure.
