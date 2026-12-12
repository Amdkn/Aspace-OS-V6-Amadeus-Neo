-- WorkGraph V2 — proposition Duet, 2026-12-12. NON APPLIQUÉ en production.
-- Principe : les 10 fronts V6-W01..W10 de aspace_v6.graph_node (STAP-001) sont l'intention ;
-- ce schéma y accroche des missions exécutables, des dépendances, des reçus et une file d'événements.
-- Aucune modification des tables STAP-001. Réversible : voir 003_workgraph_v2_down.sql.

create table aspace_v6.mission (
  id          text primary key check (id ~ '^V6-W(0[1-9]|10)-M[0-9]{2}$'),
  front_id    text not null references aspace_v6.graph_node(id),
  title       text not null check (length(title) between 3 and 200),
  owner_agent text not null check (owner_agent in ('duet','gpt','gemini','dot','muse','amadeus')),
  wave        smallint not null check (wave between 0 and 3),
  state       text not null default 'capture'
              check (state in ('capture','ready','running','review','done','blocked')),
  acceptance  text not null check (length(acceptance) > 10),
  needs_go    boolean not null default false,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table aspace_v6.mission_dependency (
  mission_id      text not null references aspace_v6.mission(id) on delete cascade,
  prerequisite_id text not null references aspace_v6.mission(id),
  primary key (mission_id, prerequisite_id),
  check (mission_id <> prerequisite_id)
);

create table aspace_v6.mission_receipt (
  id              bigint generated always as identity primary key,
  mission_id      text not null references aspace_v6.mission(id),
  evidence_url    text not null check (evidence_url ~ '^https://'),
  evidence_sha256 text check (evidence_sha256 ~ '^[0-9a-f]{64}$'),
  verified_by     text not null check (verified_by in ('duet','gpt','gemini','dot','muse','amadeus','ci')),
  created_at      timestamptz not null default now()
);

-- File d'événements (outbox). Base de l'automatisation : Realtime, pgmq ou pg_net la consomment ensuite.
create table aspace_v6.mission_event (
  id          bigint generated always as identity primary key,
  mission_id  text not null,
  event_type  text not null check (event_type in ('created','state_changed','receipt_added')),
  old_state   text,
  new_state   text,
  payload     jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now()
);

-- 1. Une mission s'accroche uniquement à un front stratégique du graphe work.
create function aspace_v6.mission_front_guard() returns trigger language plpgsql set search_path = '' as $$
begin
  if not exists (select 1 from aspace_v6.graph_node g
                 where g.id = new.front_id and g.graph = 'work' and g.kind = 'strategic_front') then
    raise exception 'mission % : % n''est pas un front stratégique du graphe work', new.id, new.front_id;
  end if;
  if new.id not like new.front_id || '-M%' then
    raise exception 'mission % : identifiant incohérent avec le front %', new.id, new.front_id;
  end if;
  return new;
end $$;

-- 2. Transitions : running exige des prérequis done ; done exige un reçu.
create function aspace_v6.mission_state_guard() returns trigger language plpgsql set search_path = '' as $$
begin
  if new.state = 'running' and exists (
       select 1 from aspace_v6.mission_dependency d join aspace_v6.mission p on p.id = d.prerequisite_id
       where d.mission_id = new.id and p.state <> 'done') then
    raise exception 'mission % : un prérequis n''est pas terminé', new.id;
  end if;
  if new.state = 'done' and not exists (select 1 from aspace_v6.mission_receipt r where r.mission_id = new.id) then
    raise exception 'mission % : pas de clôture sans reçu', new.id;
  end if;
  new.updated_at := now();
  return new;
end $$;

-- 3. Reçus et événements en ajout seul.
create function aspace_v6.append_only() returns trigger language plpgsql set search_path = '' as $$
begin
  raise exception '% est en ajout seul', tg_table_name;
end $$;

-- 4. Émission d'événements.
create function aspace_v6.mission_emit() returns trigger language plpgsql set search_path = '' as $$
begin
  if tg_table_name = 'mission' then
    if tg_op = 'INSERT' then
      insert into aspace_v6.mission_event(mission_id, event_type, new_state, payload)
      values (new.id, 'created', new.state, jsonb_build_object('front', new.front_id, 'owner', new.owner_agent, 'wave', new.wave));
    elsif new.state is distinct from old.state then
      insert into aspace_v6.mission_event(mission_id, event_type, old_state, new_state, payload)
      values (new.id, 'state_changed', old.state, new.state, jsonb_build_object('owner', new.owner_agent));
    end if;
  else
    insert into aspace_v6.mission_event(mission_id, event_type, payload)
    values (new.mission_id, 'receipt_added', jsonb_build_object('evidence_url', new.evidence_url, 'verified_by', new.verified_by));
  end if;
  return new;
end $$;

create trigger mission_front before insert or update of front_id, id on aspace_v6.mission
  for each row execute function aspace_v6.mission_front_guard();
create trigger mission_state before insert or update on aspace_v6.mission
  for each row execute function aspace_v6.mission_state_guard();
create trigger mission_emit after insert or update on aspace_v6.mission
  for each row execute function aspace_v6.mission_emit();
create trigger receipt_emit after insert on aspace_v6.mission_receipt
  for each row execute function aspace_v6.mission_emit();
create trigger receipt_append_only before update or delete on aspace_v6.mission_receipt
  for each row execute function aspace_v6.append_only();
create trigger event_append_only before update or delete on aspace_v6.mission_event
  for each row execute function aspace_v6.append_only();

-- Même posture que graph_node : RLS active, accès par le rôle de service uniquement tant qu'aucune politique n'est décidée.
alter table aspace_v6.mission            enable row level security;
alter table aspace_v6.mission_dependency enable row level security;
alter table aspace_v6.mission_receipt    enable row level security;
alter table aspace_v6.mission_event      enable row level security;
