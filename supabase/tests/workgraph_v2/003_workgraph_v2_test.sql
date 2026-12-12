-- Tests de la proposition WorkGraph V2. Chaque bloc doit lever une erreur (attendue) ou réussir.
\set ON_ERROR_STOP 1
create or replace function pg_temp.expect_error(sql text, label text) returns text language plpgsql as $$
begin
  execute sql;
  raise exception 'ÉCHEC % : aucune erreur levée', label;
exception when others then
  if sqlerrm like 'ÉCHEC%' then raise; end if;
  return 'OK ' || label || ' -> ' || sqlerrm;
end $$;
select pg_temp.expect_error($q$insert into aspace_v6.mission(id,front_id,title,owner_agent,wave,acceptance) values ('V6-W01-M99','K-1','x titre','duet',0,'critère suffisant')$q$, 'T1 front non stratégique refusé');
select pg_temp.expect_error($q$insert into aspace_v6.mission(id,front_id,title,owner_agent,wave,acceptance) values ('V6-W02-M98','V6-W01','x titre','duet',0,'critère suffisant')$q$, 'T2 identifiant incohérent refusé');
select pg_temp.expect_error($q$update aspace_v6.mission set state='done' where id='V6-W01-M01'$q$, 'T3 done sans reçu refusé');
select pg_temp.expect_error($q$update aspace_v6.mission set state='running' where id='V6-W01-M02'$q$, 'T4 running avec prérequis non terminé refusé');
insert into aspace_v6.mission_receipt(mission_id,evidence_url,verified_by) values ('V6-W01-M01','https://github.com/Amdkn/Aspace-OS-V6-Amadeus-Neo/actions/runs/1','ci');
update aspace_v6.mission set state='done' where id='V6-W01-M01';
select 'OK T5 done avec reçu accepté' where (select state from aspace_v6.mission where id='V6-W01-M01')='done';
update aspace_v6.mission set state='running' where id='V6-W01-M02';
select 'OK T6 running quand prérequis done' where (select state from aspace_v6.mission where id='V6-W01-M02')='running';
select pg_temp.expect_error($q$update aspace_v6.mission_receipt set verified_by='duet'$q$, 'T7 reçu non modifiable');
select pg_temp.expect_error($q$delete from aspace_v6.mission_event$q$, 'T8 événements non effaçables');
select pg_temp.expect_error($q$insert into aspace_v6.mission_receipt(mission_id,evidence_url,verified_by) values ('V6-W01-M01','http://x','ci')$q$, 'T9 preuve non https refusée');
select pg_temp.expect_error($q$insert into aspace_v6.mission_dependency values ('V6-W01-M01','V6-W01-M01')$q$, 'T10 auto-dépendance refusée');
select 'OK T11 événements émis: '||string_agg(event_type||'='||n, ', ') from (select event_type, count(*) n from aspace_v6.mission_event group by 1 order by 1) s;
select 'OK T12 fronts STAP-001 intacts: '||count(*) from aspace_v6.graph_node where graph='work' and status='proposed';
