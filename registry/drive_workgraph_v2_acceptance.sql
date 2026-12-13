
do $test$
declare r aspace_v6.registry_sync_run%rowtype; sid text; m jsonb; p text; result_json jsonb; action_json jsonb; e int; before_count int; begin
 select * into strict r from aspace_v6.registry_sync_run order by scan_started_at desc limit 1;
 select count(*) into before_count from aspace_v6.registry_action_run;
 begin
  sid:=aspace_v6.registry_scan_start(r.root_native_id,(select x from jsonb_array_elements(r.manifest) x where x->>'native_id'=r.root_native_id));
  begin perform aspace_v6.registry_scan_finish(sid); raise exception 'unexpected successful incomplete finish' using errcode='P9998';
  exception when others then if sqlerrm<>'pending folders' then raise; end if; end;
  select x->>'native_id' into p from jsonb_array_elements(r.manifest) x where x->>'name'='Areas OS';
  -- Fixture stays entirely inside rollback subtransaction.
  select jsonb_agg(case when x->>'native_id'=p then x||jsonb_build_object('modified_at','2099-01-01T00:00:00Z') else x end order by x->>'native_id') into m from jsonb_array_elements(r.manifest) x;
  result_json:=aspace_v6.reconcile_drive_registry(r.root_native_id,'registry-rollback-test:'||gen_random_uuid(),clock_timestamp(),m);
  select summary into strict action_json from aspace_v6.registry_action_run where run_id=result_json->>'run_id';
  if (action_json->>'changes')::int<>1 or (action_json->>'routed')::int<>jsonb_array_length(r.manifest) then raise exception 'change routing failed'; end if;
  select count(*) into e from aspace_v6.mission_event where mission_id='V6-W03-M04' and event_type='registry_reconciled' and payload->>'evidence_sha256'=(select evidence_sha256 from aspace_v6.registry_action_run where run_id=result_json->>'run_id');
  if e<>1 then raise exception 'expected one event'; end if;
  perform aspace_v6.registry_route_run(result_json->>'run_id');
  if (select count(*) from aspace_v6.registry_action_run where run_id=result_json->>'run_id')<>1 then raise exception 'route replay duplicates'; end if;
  raise exception 'rollback verified fixture' using errcode='P9999';
 exception when sqlstate 'P9999' then null; end;
 if (select count(*) from aspace_v6.registry_action_run)<>before_count then raise exception 'test leaked'; end if;
end $test$;