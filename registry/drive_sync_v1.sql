
create table aspace_v6.registry_sync_run (
 run_id text primary key, root_native_id text not null, scan_started_at timestamptz not null,
 recorded_at timestamptz not null default clock_timestamp(), snapshot_sha256 text not null check(snapshot_sha256 ~ '^[a-f0-9]{64}$'),
 manifest jsonb not null, result jsonb not null
);
alter table aspace_v6.registry_sync_run enable row level security;
revoke all on aspace_v6.registry_sync_run from public,anon,authenticated,service_role;
create index registry_sync_run_root_time on aspace_v6.registry_sync_run(root_native_id,scan_started_at desc);
create trigger registry_sync_run_append_only before update or delete on aspace_v6.registry_sync_run for each row execute function aspace_v6.append_only();

create function aspace_v6.reconcile_drive_registry(p_root text,p_run text,p_started timestamptz,p_items jsonb)
returns jsonb language plpgsql security invoker set search_path = pg_catalog,aspace_v6 as $$
declare
 m jsonb; previous jsonb; old_run aspace_v6.registry_sync_run%rowtype; r record;
 aid text; pid text; h text; old_h text; url text; root_url text;
 n int; reachable int; assets int:=0; observations int:=0; relations int:=0; missing jsonb; result_json jsonb;
 snap text; changed boolean; affected int;
begin
 if p_root !~ '^[A-Za-z0-9_-]{10,200}$' or p_run is null or length(p_run) not between 1 and 160 or p_started is null or p_started > clock_timestamp()+interval '5 minutes' then raise exception 'invalid scan identity'; end if;
 if jsonb_typeof(p_items) is distinct from 'array' then raise exception 'manifest must be array'; end if;
 n:=jsonb_array_length(p_items);
 if n<1 or n>10000 then raise exception 'invalid manifest size'; end if;
 if exists(select 1 from jsonb_to_recordset(p_items) x(native_id text,parent_id text,name text,kind text,modified_at text,mime_type text) where native_id is null or native_id !~ '^[A-Za-z0-9_-]{10,200}$' or name is null or kind is null or kind not in ('folder','file') or (native_id=p_root and (parent_id is not null or kind<>'folder')) or (native_id<>p_root and parent_id is null)) then raise exception 'invalid item'; end if;
 if (select count(distinct x->>'native_id') from jsonb_array_elements(p_items) x)<>n then raise exception 'duplicate native identity'; end if;
 if exists(select 1 from jsonb_array_elements(p_items) x where x->>'native_id'<>p_root and not exists(select 1 from jsonb_array_elements(p_items) p where p->>'native_id'=x->>'parent_id' and p->>'kind'='folder')) then raise exception 'missing parent'; end if;
 with recursive t(id) as (select p_root where exists(select 1 from jsonb_array_elements(p_items) x where x->>'native_id'=p_root) union select x->>'native_id' from t join lateral jsonb_array_elements(p_items) x on x->>'parent_id'=t.id) select count(*) into reachable from t;
 if reachable<>n then raise exception 'unreachable items or cycle'; end if;
 select jsonb_agg(to_jsonb(x) order by x.native_id) into m from jsonb_to_recordset(p_items) x(native_id text,parent_id text,name text,kind text,modified_at text,mime_type text);
 snap:=encode(sha256(convert_to(m::text,'UTF8')),'hex');
 perform pg_advisory_xact_lock(hashtextextended('drive-registry:'||p_root,0));
 select * into old_run from aspace_v6.registry_sync_run where run_id=p_run;
 if found then
  if old_run.snapshot_sha256<>snap or old_run.root_native_id<>p_root or old_run.scan_started_at<>p_started then raise exception 'run id collision'; end if;
  return old_run.result||jsonb_build_object('replay',true);
 end if;
 select manifest into previous from aspace_v6.registry_sync_run where root_native_id=p_root order by scan_started_at desc limit 1;
 if exists(select 1 from aspace_v6.registry_sync_run where root_native_id=p_root and scan_started_at>=p_started) then raise exception 'stale scan'; end if;
 if not exists(select 1 from aspace_v6.asset where native_id=p_root and provider in ('google_drive','gdrive') and kind='folder') then raise exception 'unregistered root'; end if;
 if previous is null then
  with recursive t(id,native_id) as (select id,native_id from aspace_v6.asset where native_id=p_root and provider in ('google_drive','gdrive') union select a.id,a.native_id from t join aspace_v6.asset_relation ar on ar.to_id=t.id and ar.predicate='part_of' and ar.status='observed' join aspace_v6.asset a on a.id=ar.from_id) select coalesce(jsonb_agg(jsonb_build_object('native_id',native_id)),'[]'::jsonb) into previous from t;
 end if;
 select coalesce(jsonb_agg(distinct x->>'native_id'),'[]'::jsonb) into missing from jsonb_array_elements(previous) x where not exists(select 1 from jsonb_array_elements(m) y where y->>'native_id'=x->>'native_id');
 root_url:='https://drive.google.com/drive/folders/'||p_root;
 for r in select * from jsonb_to_recordset(m) x(native_id text,parent_id text,name text,kind text,modified_at text,mime_type text) loop
  select id into aid from aspace_v6.asset where native_id=r.native_id and provider in ('google_drive','gdrive') order by (provider='google_drive') desc,id limit 1;
  if aid is null then
   aid:='asset:'||encode(sha256(convert_to(replace(jsonb_build_array('google_drive','my_drive_root',r.native_id)::text,', ',','),'UTF8')),'hex');
   insert into aspace_v6.asset(id,provider,scope,native_id,identity_quality,kind) values(aid,'google_drive','my_drive_root',r.native_id,'native_id',r.kind) on conflict do nothing;
   get diagnostics affected=row_count; assets:=assets+affected;
  end if;
  h:=encode(sha256(convert_to(to_jsonb(r)::text,'UTF8')),'hex');
  select source_digest into old_h from aspace_v6.observation where asset_id=aid order by observed_at desc,id desc limit 1;
  if old_h is distinct from h then
   url:=case when r.kind='folder' then 'https://drive.google.com/drive/folders/' else 'https://drive.google.com/open?id=' end||r.native_id;
   insert into aspace_v6.observation(id,asset_id,observed_at,name,state,source_ref,source_digest) values('observation:'||encode(sha256(convert_to(jsonb_build_array(aid,p_run,h)::text,'UTF8')),'hex'),aid,clock_timestamp(),r.name,null,url,h);
   observations:=observations+1;
  end if;
 end loop;
 for r in select * from jsonb_to_recordset(m) x(native_id text,parent_id text,name text,kind text) where parent_id is not null loop
  select id into aid from aspace_v6.asset where native_id=r.native_id and provider in ('google_drive','gdrive') order by (provider='google_drive') desc,id limit 1;
  select id into pid from aspace_v6.asset where native_id=r.parent_id and provider in ('google_drive','gdrive') order by (provider='google_drive') desc,id limit 1;
  if not exists(select 1 from aspace_v6.asset_relation where from_id=aid and to_id=pid and predicate='part_of' and status='observed') then
   insert into aspace_v6.asset_relation(id,from_id,to_id,predicate,status,source_ref) values('relation:'||encode(sha256(convert_to(replace(jsonb_build_array(aid,'part_of',pid)::text,', ',','),'UTF8')),'hex'),aid,pid,'part_of','observed',root_url) on conflict do nothing;
   get diagnostics affected=row_count; relations:=relations+affected;
  end if;
 end loop;
 changed:=assets>0 or observations>0 or relations>0 or jsonb_array_length(missing)>0;
 result_json:=jsonb_build_object('run_id',p_run,'snapshot_sha256',snap,'items',n,'new_assets',assets,'new_observations',observations,'new_relations',relations,'missing_not_deleted',missing,'changed',changed,'replay',false);
 insert into aspace_v6.registry_sync_run(run_id,root_native_id,scan_started_at,snapshot_sha256,manifest,result) values(p_run,p_root,p_started,snap,m,result_json);
 insert into aspace_v6.coverage(id,scope,status,limitation,source_ref,observed_at) values('coverage:'||encode(sha256(convert_to(p_run,'UTF8')),'hex'),'google_drive:v6_tree:'||p_root,'partial','Visible metadata manifest; no deletion inference, permissions or content verification. See registry_sync_run '||p_run,root_url,clock_timestamp());
 return result_json;
end $$;
revoke all on function aspace_v6.reconcile_drive_registry(text,text,timestamptz,jsonb) from public,anon,authenticated,service_role;
