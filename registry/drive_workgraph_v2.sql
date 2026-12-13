
-- Additive bridge; no existing missions or historical observations rewritten.
create table aspace_v6.registry_scan (
 scan_id text primary key, root_native_id text not null, started_at timestamptz not null default clock_timestamp(),
 root_item jsonb not null, state text not null default 'collecting' check(state in ('collecting','completed','abandoned')),
 finished_at timestamptz
);
create unique index registry_one_open_scan on aspace_v6.registry_scan(root_native_id) where state='collecting';
create table aspace_v6.registry_scan_folder (
 scan_id text not null references aspace_v6.registry_scan(scan_id), folder_id text not null,
 children jsonb, captured_at timestamptz, primary key(scan_id,folder_id)
);
create table aspace_v6.registry_action_run (
 run_id text primary key references aspace_v6.registry_sync_run(run_id),
 mission_id text not null references aspace_v6.mission(id),
 created_at timestamptz not null default clock_timestamp(),
 changes jsonb not null, routes jsonb not null, summary jsonb not null,
 evidence_sha256 text not null check(evidence_sha256 ~ '^[0-9a-f]{64}$')
);
alter table aspace_v6.registry_scan enable row level security;
alter table aspace_v6.registry_scan_folder enable row level security;
alter table aspace_v6.registry_action_run enable row level security;
revoke all on aspace_v6.registry_scan,aspace_v6.registry_scan_folder,aspace_v6.registry_action_run from public,anon,authenticated,service_role;
create trigger registry_action_immutable before update or delete on aspace_v6.registry_action_run for each row execute function aspace_v6.append_only();

-- A standing mission, not one issue per file. Individual deltas live in the action ledger.
insert into aspace_v6.mission(id,front_id,title,owner_agent,wave,state,acceptance,needs_go)
values('V6-W03-M04','V6-W03','Réconciliation continue Drive : routage institutionnel et preuve des changements','amadeus',1,'running','Chaque manifeste validé est classé et comparé, les écarts sont conservés et les événements sont livrés sans doublon. Mission continue, pas de clôture automatique.',false);
alter table aspace_v6.mission_event drop constraint mission_event_event_type_check;
alter table aspace_v6.mission_event add constraint mission_event_event_type_check check(event_type in ('created','state_changed','receipt_added','registry_reconciled'));

create function aspace_v6.registry_scan_start(p_root text,p_item jsonb) returns text
language plpgsql security invoker set search_path=pg_catalog,aspace_v6 as $$
declare sid text; begin
 if p_item->>'native_id' is distinct from p_root or p_item->>'kind' is distinct from 'folder' or p_item->>'parent_id' is not null or p_item->>'name' is null then raise exception 'invalid root item'; end if;
 if not exists(select 1 from aspace_v6.asset where provider='google_drive' and native_id=p_root and kind='folder') then raise exception 'unknown root'; end if;
 perform pg_advisory_xact_lock(hashtextextended('registry-scan:'||p_root,0));
 select scan_id into sid from aspace_v6.registry_scan where root_native_id=p_root and state='collecting';
 if found then return sid; end if;
 sid:='drive-scan:'||gen_random_uuid()::text;
 insert into aspace_v6.registry_scan(scan_id,root_native_id,root_item) values(sid,p_root,p_item);
 insert into aspace_v6.registry_scan_folder(scan_id,folder_id) values(sid,p_root);
 return sid;
end $$;
create function aspace_v6.registry_scan_accept(p_scan text,p_folder text,p_children jsonb) returns integer
language plpgsql security invoker set search_path=pg_catalog,aspace_v6 as $$
declare old jsonb; st text; normalized jsonb; begin
 select state into st from aspace_v6.registry_scan where scan_id=p_scan for update;
 if st is distinct from 'collecting' then raise exception 'scan not open'; end if;
 select children into old from aspace_v6.registry_scan_folder where scan_id=p_scan and folder_id=p_folder for update;
 if not found then raise exception 'folder not discovered'; end if;
 if jsonb_typeof(p_children) is distinct from 'array' then raise exception 'children must be array'; end if;
 if exists(select 1 from jsonb_array_elements(p_children) x where x->>'native_id' is null or x->>'native_id' !~ '^[A-Za-z0-9_-]{10,200}$' or x->>'parent_id' is distinct from p_folder or x->>'native_id'=p_folder or x->>'name' is null or coalesce(x->>'kind','') not in ('folder','file')) then raise exception 'invalid child'; end if;
 if (select count(distinct x->>'native_id') from jsonb_array_elements(p_children) x)<>jsonb_array_length(p_children) then raise exception 'duplicate child'; end if;
 select coalesce(jsonb_agg(to_jsonb(x) order by x.native_id),'[]'::jsonb) into normalized from jsonb_to_recordset(p_children) x(native_id text,parent_id text,name text,kind text,modified_at text,mime_type text);
 if old is not null then if old<>normalized then raise exception 'folder checkpoint collision'; end if; return jsonb_array_length(old); end if;
 update aspace_v6.registry_scan_folder set children=normalized,captured_at=clock_timestamp() where scan_id=p_scan and folder_id=p_folder;
 insert into aspace_v6.registry_scan_folder(scan_id,folder_id) select p_scan,x->>'native_id' from jsonb_array_elements(normalized) x where x->>'kind'='folder' on conflict do nothing;
 return jsonb_array_length(normalized);
end $$;
create function aspace_v6.registry_scan_finish(p_scan text) returns jsonb
language plpgsql security invoker set search_path=pg_catalog,aspace_v6 as $$
declare s aspace_v6.registry_scan%rowtype; m jsonb; out_json jsonb; begin
 select * into strict s from aspace_v6.registry_scan where scan_id=p_scan for update;
 if s.state='completed' then select result into out_json from aspace_v6.registry_sync_run where run_id=p_scan; return out_json||jsonb_build_object('replay',true); end if;
 if s.state<>'collecting' then raise exception 'scan not open'; end if;
 if exists(select 1 from aspace_v6.registry_scan_folder where scan_id=p_scan and children is null) then raise exception 'pending folders'; end if;
 -- Avoid finalizing an ancient mixed snapshot or silently superseding a newer direct scan.
 if s.started_at<clock_timestamp()-interval '24 hours' then raise exception 'scan too old; abandon and rescan'; end if;
 select jsonb_build_array(s.root_item)||coalesce(jsonb_agg(x),'[]'::jsonb) into m from aspace_v6.registry_scan_folder f cross join lateral jsonb_array_elements(f.children) x where f.scan_id=p_scan;
 out_json:=aspace_v6.reconcile_drive_registry(s.root_native_id,p_scan,s.started_at,m);
 update aspace_v6.registry_scan set state='completed',finished_at=clock_timestamp() where scan_id=p_scan;
 return out_json;
end $$;

create function aspace_v6.registry_route_run(p_run text) returns jsonb
language plpgsql security invoker set search_path=pg_catalog,aspace_v6 as $$
declare s aspace_v6.registry_sync_run%rowtype; previous jsonb; delta jsonb; routes jsonb; summary jsonb; digest text; mid text:='V6-W03-M04'; begin
 select * into strict s from aspace_v6.registry_sync_run where run_id=p_run;
 perform pg_advisory_xact_lock(hashtextextended('registry-route:'||s.root_native_id,0));
 select a.summary into summary from aspace_v6.registry_action_run a where a.run_id=p_run;
 if found then return summary||jsonb_build_object('replay',true); end if;
 select manifest into previous from aspace_v6.registry_sync_run where root_native_id=s.root_native_id and scan_started_at<s.scan_started_at order by scan_started_at desc limit 1;
 previous:=coalesce(previous,'[]'::jsonb);
 with old as (select x->>'native_id' id,x from jsonb_array_elements(previous) x),
 curr as (select x->>'native_id' id,x from jsonb_array_elements(s.manifest) x),
 d as (select coalesce(c.id,o.id) native_id,case when o.id is null then 'added' when c.id is null then 'missing' when c.x->>'parent_id' is distinct from o.x->>'parent_id' then 'moved' when c.x->>'name' is distinct from o.x->>'name' then 'renamed' else 'updated' end change_type from curr c full join old o using(id) where c.x is distinct from o.x)
 select coalesce(jsonb_agg(to_jsonb(d) order by native_id),'[]'::jsonb) into delta from d;
 -- Route by verified structural ancestry, not by guesses about content.
 with recursive items as (select * from jsonb_to_recordset(s.manifest) x(native_id text,parent_id text,name text,kind text)),
 walk as (select native_id,parent_id,name,kind,0 depth,'ROOT'::text os,null::text domain,null::text framework from items where native_id=s.root_native_id
 union all select i.native_id,i.parent_id,i.name,i.kind,w.depth+1,
 case when w.depth=0 then case i.name when 'Tech OS' then 'TECH' when 'Life OS' then 'LIFE' when 'Areas OS' then 'AREAS' when 'A0 — Amadeus Neo' then 'A0' else 'ROOT' end else w.os end,
 case when w.os='AREAS' and w.depth=1 and i.kind='folder' and i.name ~ '^LD0[1-8]([[:space:]]|$)' then left(i.name,4) else w.domain end,
 case when w.os='LIFE' and w.depth=1 and i.kind='folder' and i.name ~ '^2[1-6]_' then split_part(i.name,'_',1) else w.framework end
 from walk w join items i on i.parent_id=w.native_id)
 select coalesce(jsonb_agg(jsonb_build_object('native_id',native_id,'parent_id',parent_id,'os',os,'domain',domain,'framework',framework,'kind',kind) order by native_id),'[]'::jsonb) into routes from walk;
 if jsonb_array_length(routes)<>jsonb_array_length(s.manifest) then raise exception 'routing coverage mismatch'; end if;
 summary:=jsonb_build_object('run_id',p_run,'snapshot_sha256',s.snapshot_sha256,'routed',jsonb_array_length(routes),'changes',jsonb_array_length(delta),'missing', (select count(*) from jsonb_array_elements(delta) x where x->>'change_type'='missing'),'domains',(select count(distinct x->>'domain') from jsonb_array_elements(routes) x),'frameworks',(select count(distinct x->>'framework') from jsonb_array_elements(routes) x),'bootstrap',previous='[]'::jsonb);
 digest:=encode(sha256(convert_to(jsonb_build_object('summary',summary,'changes',delta,'routes',routes)::text,'UTF8')),'hex');
 insert into aspace_v6.registry_action_run(run_id,mission_id,changes,routes,summary,evidence_sha256) values(p_run,mid,delta,routes,summary,digest);
 if jsonb_array_length(delta)>0 then
 insert into aspace_v6.mission_event(mission_id,event_type,payload) values(mid,'registry_reconciled',jsonb_build_object('changes',jsonb_array_length(delta),'routed',jsonb_array_length(routes),'evidence_sha256',digest,'bootstrap',previous='[]'::jsonb));
 end if;
 return summary;
end $$;
create function aspace_v6.registry_route_trigger() returns trigger language plpgsql security invoker set search_path=pg_catalog,aspace_v6 as $$ begin perform aspace_v6.registry_route_run(new.run_id); return new; end $$;
create trigger registry_route_after_insert after insert on aspace_v6.registry_sync_run for each row execute function aspace_v6.registry_route_trigger();
revoke all on function aspace_v6.registry_scan_start(text,jsonb),aspace_v6.registry_scan_accept(text,text,jsonb),aspace_v6.registry_scan_finish(text),aspace_v6.registry_route_run(text),aspace_v6.registry_route_trigger() from public,anon,authenticated,service_role;
-- Current routing is derived from the newest completed journal, not the historical part_of edges.
create view aspace_v6.registry_current_route with (security_invoker=true) as
select s.root_native_id,s.run_id,x.* from (select distinct on (r.root_native_id) r.root_native_id,r.run_id,a.routes from aspace_v6.registry_sync_run r join aspace_v6.registry_action_run a using(run_id) order by r.root_native_id,r.scan_started_at desc) s cross join lateral jsonb_to_recordset(s.routes) x(native_id text,parent_id text,os text,domain text,framework text,kind text);
revoke all on aspace_v6.registry_current_route from public,anon,authenticated,service_role;
