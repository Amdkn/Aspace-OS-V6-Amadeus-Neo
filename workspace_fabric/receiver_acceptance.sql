-- Isolated PostgreSQL acceptance only. Never run on production. Requires the two candidate schemas.
begin;
do $$
declare
 sc text:='wf02-fixture-root'; src text:='urn:aspace:workspace:drive:wf02-fixture-root';
 e jsonb; bad jsonb; b jsonb; w text; d text; a jsonb;
begin
 insert into aspace_v6.workspace_ingest_scope(scope,principal,cursor_token,baseline_ref)
 values(sc,current_user,'t1','synthetic-baseline');
 e:=jsonb_build_object('specversion','1.0','source',src,'id',repeat('a',64),'datacontenttype','application/json',
 'type','aspace.workspace.asset.observed.v1','time','2026-12-17T15:00:00Z','subject','fixture-a',
 'data',jsonb_build_object('native_id','fixture-a','observation','observed','version','123','name','Synthetic','mime_type','text/plain','trashed',false,'author_status','unknown'));
 b:=jsonb_build_object('schema','aspace.workspace.batch.v1','scope',sc,'cursor','t1','next','t2','terminal',true,'events',jsonb_build_array(e));
 w:=b::text; d:=encode(sha256(convert_to(w,'UTF8')),'hex');
 a:=aspace_v6.workspace_commit_batch(sc,w,d);
 if a->>'accepted' is distinct from '1' then raise exception 'FAIL initial'; end if;
 if aspace_v6.workspace_commit_batch(sc,w,d) is distinct from a then raise exception 'FAIL replay'; end if;
 if (select count(*) from aspace_v6.workspace_event_inbox where scope=sc)<>1 then raise exception 'FAIL dedup'; end if;
 if (select cursor_token from aspace_v6.workspace_ingest_scope where scope=sc)<>'t2' then raise exception 'FAIL cursor'; end if;
 begin
   perform aspace_v6.workspace_commit_batch(sc,w,repeat('b',64)); raise exception 'FAIL tampered';
 exception when raise_exception then if sqlerrm<>'BATCH_DIGEST' then raise; end if; end;
 b:=jsonb_set(b,'{next}','"t9"');w:=b::text;d:=encode(sha256(convert_to(w,'UTF8')),'hex');
 begin
   perform aspace_v6.workspace_commit_batch(sc,w,d); raise exception 'FAIL page collision';
 exception when raise_exception then if sqlerrm<>'PAGE_COLLISION' then raise; end if; end;
 bad:=jsonb_set(e,'{source}','"outside"'); bad:=jsonb_set(bad,'{id}',to_jsonb(repeat('c',64)));
 e:=jsonb_set(e,'{id}',to_jsonb(repeat('d',64)));
 b:=jsonb_build_object('schema','aspace.workspace.batch.v1','scope',sc,'cursor','t2','next','t3','terminal',true,'events',jsonb_build_array(e,bad));
 w:=b::text;d:=encode(sha256(convert_to(w,'UTF8')),'hex');
 begin
   perform aspace_v6.workspace_commit_batch(sc,w,d); raise exception 'FAIL invalid second event';
 exception when raise_exception then if sqlerrm<>'EVENT_SHAPE' then raise; end if; end;
 if (select count(*) from aspace_v6.workspace_event_inbox where scope=sc)<>1 or
    (select cursor_token from aspace_v6.workspace_ingest_scope where scope=sc)<>'t2'
 then raise exception 'FAIL atomic rollback'; end if;
 b:=jsonb_build_object('schema','aspace.workspace.batch.v1','scope',sc,'cursor','t2','next','t2','terminal',true,'events','[]'::jsonb);
 w:=b::text;d:=encode(sha256(convert_to(w,'UTF8')),'hex');
 a:=aspace_v6.workspace_commit_batch(sc,w,d);
 if a->>'accepted' is distinct from '0' or (select count(*) from aspace_v6.workspace_batch_receipt where scope=sc)<>1
 then raise exception 'FAIL idle page'; end if;
 raise notice 'WF02 SQL acceptance passed';
end $$;
rollback;
