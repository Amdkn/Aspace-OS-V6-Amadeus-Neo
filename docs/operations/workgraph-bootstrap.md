# WorkGraph bootstrap receipts

The operational WorkGraph is in Supabase. GitHub holds code and CI evidence and is not another writable mission register.

| Change | Evidence |
| --- | --- |
| STAP-001 reconciliation | GitHub PR #2; migration `20261211222705_stap001_estate_foundation` was already deployed and was not replayed. |
| WorkGraph V2 | GitHub PR #3 and PostgreSQL 17 run `48925713022`; Supabase native deployment receipt `20261212033346_workgraph_v2_and_seed_missions`. The public SQL is the schema artifact; the live deployment combined that schema and a private seed. Do not infer equivalence from the filenames or replay the schema blindly. |
| Queue extensions | Supabase receipts `20261212033523_v6_enable_queues_and_pg_net` and `20261212033532_v6_enable_pg_cron`. Enabling extensions does not start a consumer or schedule a job. |
| Realtime publication | Supabase receipt `20261212033539_v6_publish_workgraph_tables_to_realtime`. This is not a proof of a connected UI subscriber. |
| Automatic merge test | GitHub PR #7 and run `48926625606`, pre- and post-merge artifacts; canary target only. |
| Main protection | Ruleset `29336847` with required GitHub Actions checks and no bypass. |
| Vercel production link | HTTP revision probe for the linked repository. HTTP health does not establish WorkGraph or Madinat readiness. |
