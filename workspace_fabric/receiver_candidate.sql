-- WF02 sandbox candidate. Requires schema_candidate.sql. No production migration/grants.
begin;
create table aspace_v6.workspace_ingest_scope (
 scope text primary key check(scope ~ '^[A-Za-z0-9_-]{10,200}$'),
 principal name not null,
 cursor_token text not null check(length(cursor_token) between 1 and 8192),
 baseline_ref text not null check(length(trim(baseline_ref))>0),
 updated_at timestamptz not null default clock_timestamp()
);
create table aspace_v6.workspace_batch_receipt (
 scope text not null references aspace_v6.workspace_ingest_scope(scope),
 cursor_token text not null,
 next_token text not null,
 digest text not null check(digest ~ '^[0-9a-f]{64}$'),
 accepted integer not null check(accepted between 0 and 100),
 terminal boolean not null,
 committed_at timestamptz not null default clock_timestamp(),
 primary key(scope,cursor_token)
);
alter table aspace_v6.workspace_ingest_scope enable row level security;
alter table aspace_v6.workspace_batch_receipt enable row level security;
revoke all on aspace_v6.workspace_ingest_scope,aspace_v6.workspace_batch_receipt from public,anon,authenticated,service_role;

-- Internal invocation by a future dedicated authorized server role, after receiver.js validates
-- canonical bytes, each event hash and independent root membership. Never expose this as public RPC.
-- One transaction covers all event inserts, batch receipt and cursor advancement.
create function aspace_v6.workspace_commit_batch(p_scope text,p_wire text,p_digest text)
returns jsonb language plpgsql security invoker set search_path=pg_catalog,aspace_v6 as $$
declare
 s aspace_v6.workspace_ingest_scope%rowtype;
 r aspace_v6.workspace_batch_receipt%rowtype;
 b jsonb; e jsonb; old_e jsonb;
 cur text; nxt text; terminal boolean; n integer; src text;
begin
 if p_scope is null or p_wire is null or p_digest is null or
    octet_length(p_wire)>4000000 or p_digest !~ '^[0-9a-f]{64}$' or
    encode(sha256(convert_to(p_wire,'UTF8')),'hex') is distinct from p_digest
 then raise exception 'BATCH_DIGEST'; end if;
 b:=p_wire::jsonb;
 if jsonb_typeof(b) is distinct from 'object' or b->>'schema' is distinct from 'aspace.workspace.batch.v1'
    or b->>'scope' is distinct from p_scope
    or jsonb_typeof(b->'cursor') is distinct from 'string'
    or jsonb_typeof(b->'next') is distinct from 'string'
    or jsonb_typeof(b->'terminal') is distinct from 'boolean'
    or jsonb_typeof(b->'events') is distinct from 'array'
 then raise exception 'BATCH_SHAPE'; end if;
 cur:=b->>'cursor'; nxt:=b->>'next'; terminal:=(b->>'terminal')::boolean;
 n:=jsonb_array_length(b->'events');
 if length(cur) not between 1 and 8192 or length(nxt) not between 1 and 8192 or n>100
    or (cur=nxt and (not terminal or n<>0))
 then raise exception 'BATCH_FIELDS'; end if;
 select * into s from aspace_v6.workspace_ingest_scope where scope=p_scope for update;
 if not found or s.principal is distinct from current_user then raise exception 'SCOPE_DENIED'; end if;
 -- A no-change terminal poll must not consume the cursor forever.
 if cur=nxt then
   if s.cursor_token is distinct from cur then raise exception 'CURSOR_CONFLICT'; end if;
   return jsonb_build_object('durable',true,'scope',p_scope,'cursor',cur,'next',nxt,'digest',p_digest,'accepted',0);
 end if;
 select * into r from aspace_v6.workspace_batch_receipt where scope=p_scope and cursor_token=cur;
 if found then
   if r.digest is distinct from p_digest or r.next_token is distinct from nxt or r.accepted<>n or r.terminal<>terminal
   then raise exception 'PAGE_COLLISION'; end if;
   return jsonb_build_object('durable',true,'scope',p_scope,'cursor',cur,'next',nxt,'digest',p_digest,'accepted',n);
 end if;
 if s.cursor_token is distinct from cur then raise exception 'CURSOR_CONFLICT'; end if;
 if exists(select 1 from aspace_v6.workspace_batch_receipt where scope=p_scope and cursor_token=nxt)
 then raise exception 'CURSOR_CYCLE'; end if;
 src:='urn:aspace:workspace:drive:'||p_scope;
 if (select count(distinct x->>'id') from jsonb_array_elements(b->'events') x)<>n
 then raise exception 'DUPLICATE_EVENT'; end if;
 for e in select value from jsonb_array_elements(b->'events') loop
   if e->>'specversion' is distinct from '1.0' or e->>'source' is distinct from src
      or e->>'datacontenttype' is distinct from 'application/json'
      or coalesce(e->>'id','') !~ '^[0-9a-f]{64}$'
      or coalesce(e->>'type','') not in ('aspace.workspace.asset.observed.v1','aspace.workspace.asset.unavailable.v1')
      or nullif(e->>'subject','') is null or e->'data'->>'native_id' is distinct from e->>'subject'
      or e->'data'->>'author_status' is distinct from 'unknown'
      or nullif(e->>'time','') is null
   then raise exception 'EVENT_SHAPE'; end if;
   insert into aspace_v6.workspace_event_inbox(source,event_id,scope,event_type,event_time,envelope)
   values(src,e->>'id',p_scope,e->>'type',(e->>'time')::timestamptz,e)
   on conflict(source,event_id) do nothing;
   select envelope into strict old_e from aspace_v6.workspace_event_inbox where source=src and event_id=e->>'id';
   if old_e is distinct from e then raise exception 'EVENT_COLLISION'; end if;
 end loop;
 insert into aspace_v6.workspace_batch_receipt(scope,cursor_token,next_token,digest,accepted,terminal)
 values(p_scope,cur,nxt,p_digest,n,terminal);
 update aspace_v6.workspace_ingest_scope set cursor_token=nxt,updated_at=clock_timestamp() where scope=p_scope;
 return jsonb_build_object('durable',true,'scope',p_scope,'cursor',cur,'next',nxt,'digest',p_digest,'accepted',n);
end $$;
revoke all on function aspace_v6.workspace_commit_batch(text,text,text) from public,anon,authenticated,service_role;
commit;
-- No role provisioned. No baseline seeded. The authoritative registry snapshot consumer remains to be wired.
