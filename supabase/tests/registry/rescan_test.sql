-- Rejeu de la collecte : une seconde collecte identique ne crée ni actif, ni relation, ni événement ;
-- finish rejoué renvoie le résultat déjà enregistré ; un dossier non collecté bloque la clôture.
do $t$
declare sid text; r jsonb; ev_before int; ev_after int; root jsonb;
begin
 select root_item into strict root from aspace_v6.registry_scan where root_native_id='FIXTUREroot000001' order by started_at limit 1;
 select count(*) into ev_before from aspace_v6.mission_event where event_type='registry_reconciled';
 sid:=aspace_v6.registry_scan_start('FIXTUREroot000001',root);
 if aspace_v6.registry_scan_start('FIXTUREroot000001',root)<>sid then raise exception 'second start must resume the open scan'; end if;
 begin perform aspace_v6.registry_scan_finish(sid); raise exception 'unexpected finish' using errcode='P9998';
 exception when others then if sqlerrm<>'pending folders' then raise; end if; end;
 raise notice 'OK R1 clôture refusée tant que des dossiers restent à collecter';
 perform aspace_v6.registry_scan_accept(sid,f.folder_id,f.children)
  from aspace_v6.registry_scan_folder f join aspace_v6.registry_scan s using(scan_id)
  where s.root_native_id='FIXTUREroot000001' and s.state='completed' and f.children is not null
  order by f.captured_at;
 r:=aspace_v6.registry_scan_finish(sid);
 if (r->>'changed')::boolean or (r->>'new_assets')::int<>0 or (r->>'new_relations')::int<>0 then raise exception 'unchanged rescan reported changes: %',r; end if;
 select count(*) into ev_after from aspace_v6.mission_event where event_type='registry_reconciled';
 if ev_after<>ev_before then raise exception 'unchanged rescan emitted an event'; end if;
 raise notice 'OK R2 collecte identique sans changement ni événement';
 if not (aspace_v6.registry_scan_finish(sid)->>'replay')::boolean then raise exception 'finish replay not flagged'; end if;
 raise notice 'OK R3 clôture rejouée idempotente';
end $t$;
