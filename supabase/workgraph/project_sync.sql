-- REMPLACÉ PAR L'ADR 0004 : la synchro passe par le workflow workgraph-issues-mirror (issues et règles du projet n° 14)
-- et par le tirage GitHub sans jeton (github_pull.sql, ADR 0003). Fichier gardé pour l'historique ; ne pas appliquer.
-- W01-M03 : synchro dans les deux sens entre le Projet GitHub "V6 — Sovereign WorkGraph" et aspace_v6.mission.
-- Fusion à trois voies : la base commune est le dernier état que les deux côtés partageaient (synced_state).
--   projet changé, base inchangée   -> on tire l'état dans Supabase (les règles de mission_state s'appliquent ;
--                                      un refus renvoie l'état Supabase vers le projet)
--   base changée, projet inchangé   -> on pousse l'état vers le projet
--   les deux changés                -> conflit journalisé, Supabase gagne et l'état est poussé
--   mission sans carte              -> on crée une carte brouillon avec Mission ID et Status
--   deux cartes pour une mission    -> la seconde est signalée, jamais suivie
-- La fonction Edge v6-project-sync lit le projet, appelle le plan, applique les poussées et accuse réception.
CREATE TABLE aspace_v6.project_sync_link (
  mission_id   text PRIMARY KEY REFERENCES aspace_v6.mission(id),
  item_id      text NOT NULL UNIQUE,
  synced_state text NOT NULL CHECK (synced_state IN ('capture','ready','running','review','done','blocked')),
  synced_at    timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE aspace_v6.project_sync_run (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  started_at  timestamptz NOT NULL DEFAULT clock_timestamp(),
  acked_at    timestamptz,
  items_seen  integer NOT NULL,
  pulled      integer NOT NULL DEFAULT 0,
  pushed      integer NOT NULL DEFAULT 0,
  created     integer NOT NULL DEFAULT 0,
  conflicts   integer NOT NULL DEFAULT 0,
  rejected    integer NOT NULL DEFAULT 0,
  plan        jsonb NOT NULL
);
ALTER TABLE aspace_v6.project_sync_link ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.project_sync_run ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aspace_v6.project_sync_link, aspace_v6.project_sync_run FROM PUBLIC, anon, authenticated, service_role;

-- items : [{"item_id": "...", "mission_id": "V6-W01-M03" | null, "state": "review" | null}]
CREATE FUNCTION public.v6_project_sync_plan(items jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $plan$
DECLARE
  it record; m record; base text; link_item text; actions jsonb := '[]'::jsonb; failure text; seen text[] := '{}';
  n_pull int := 0; n_push int := 0; n_create int := 0; n_conflict int := 0; n_reject int := 0;
  run_id bigint;
BEGIN
  IF jsonb_typeof(items) <> 'array' THEN RAISE EXCEPTION 'items doit être un tableau'; END IF;
  FOR it IN
    SELECT x->>'item_id' AS item_id, x->>'mission_id' AS mission_id, x->>'state' AS state
      FROM jsonb_array_elements(items) x
  LOOP
    SELECT id, state INTO m FROM aspace_v6.mission WHERE id = it.mission_id FOR UPDATE;
    IF NOT FOUND THEN
      actions := actions || jsonb_build_object('action','ignored','item_id',it.item_id,'mission_id',it.mission_id,
                                               'reason','pas de mission avec cet identifiant');
      CONTINUE;
    END IF;
    IF m.id = ANY(seen) THEN
      actions := actions || jsonb_build_object('action','duplicate','item_id',it.item_id,'mission_id',m.id,
                                               'reason','une autre carte porte déjà cette mission');
      CONTINUE;
    END IF;
    seen := seen || m.id;
    SELECT synced_state, item_id INTO base, link_item FROM aspace_v6.project_sync_link WHERE mission_id = m.id;
    IF NOT FOUND THEN
      -- Première rencontre : Supabase fait foi. Le lien n'est écrit qu'à l'accusé de réception,
      -- pour qu'une poussée ratée ne fasse jamais gagner l'ancien état du projet.
      IF it.state IS NOT DISTINCT FROM m.state THEN
        INSERT INTO aspace_v6.project_sync_link(mission_id, item_id, synced_state) VALUES (m.id, it.item_id, m.state);
      ELSE
        actions := actions || jsonb_build_object('action','push','item_id',it.item_id,'mission_id',m.id,'state',m.state,
                                                 'reason','premier rattachement, Supabase fait foi');
        n_push := n_push + 1;
      END IF;
      CONTINUE;
    END IF;
    IF link_item <> it.item_id THEN
      actions := actions || jsonb_build_object('action','duplicate','item_id',it.item_id,'mission_id',m.id,
                                               'reason','la mission est liée à une autre carte');
      CONTINUE;
    END IF;
    IF it.state IS NOT DISTINCT FROM m.state THEN
      UPDATE aspace_v6.project_sync_link SET synced_state = m.state, synced_at = clock_timestamp()
       WHERE mission_id = m.id AND synced_state <> m.state;
    ELSIF it.state IS DISTINCT FROM base AND m.state = base AND it.state IS NOT NULL THEN
      failure := NULL;
      BEGIN
        UPDATE aspace_v6.mission SET state = it.state WHERE id = m.id;
      EXCEPTION WHEN OTHERS THEN
        failure := left(SQLERRM, 200);
      END;
      IF failure IS NULL THEN
        UPDATE aspace_v6.project_sync_link SET synced_state = it.state, synced_at = clock_timestamp() WHERE mission_id = m.id;
        actions := actions || jsonb_build_object('action','pulled','item_id',it.item_id,'mission_id',m.id,'from',m.state,'state',it.state);
        n_pull := n_pull + 1;
      ELSE
        actions := actions || jsonb_build_object('action','push','item_id',it.item_id,'mission_id',m.id,'state',m.state,
                                                 'reason','refusé par Supabase : ' || failure, 'refused_state', it.state);
        n_push := n_push + 1; n_reject := n_reject + 1;
      END IF;
    ELSIF it.state IS NOT DISTINCT FROM base THEN
      actions := actions || jsonb_build_object('action','push','item_id',it.item_id,'mission_id',m.id,'state',m.state);
      n_push := n_push + 1;
    ELSE
      actions := actions || jsonb_build_object('action','push','item_id',it.item_id,'mission_id',m.id,'state',m.state,
                                               'reason','conflit, Supabase gagne','project_state',it.state,'base',base);
      n_push := n_push + 1; n_conflict := n_conflict + 1;
    END IF;
  END LOOP;

  FOR m IN
    SELECT mi.id, mi.title, mi.state FROM aspace_v6.mission mi
     WHERE NOT (mi.id = ANY(seen))   -- jamais vue, ou carte disparue du projet : Supabase la recrée
     ORDER BY mi.id
  LOOP
    actions := actions || jsonb_build_object('action','create','mission_id',m.id,'title',m.id || ' — ' || m.title,'state',m.state);
    n_create := n_create + 1;
  END LOOP;

  INSERT INTO aspace_v6.project_sync_run(items_seen, pulled, pushed, created, conflicts, rejected, plan)
  VALUES (jsonb_array_length(items), n_pull, n_push, n_create, n_conflict, n_reject, actions)
  RETURNING id INTO run_id;
  RETURN jsonb_build_object('run', run_id, 'actions', actions);
END
$plan$;

-- acks : [{"mission_id": "...", "item_id": "...", "state": "..."}] pour chaque poussée ou création réussie.
CREATE FUNCTION public.v6_project_sync_ack(run bigint, acks jsonb)
RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $ack$
DECLARE n integer;
BEGIN
  INSERT INTO aspace_v6.project_sync_link(mission_id, item_id, synced_state)
  SELECT x->>'mission_id', x->>'item_id', x->>'state' FROM jsonb_array_elements(acks) x
  ON CONFLICT (mission_id) DO UPDATE
    SET item_id = excluded.item_id, synced_state = excluded.synced_state, synced_at = clock_timestamp();
  GET DIAGNOSTICS n = ROW_COUNT;
  UPDATE aspace_v6.project_sync_run SET acked_at = clock_timestamp() WHERE id = run;
  RETURN n;
END
$ack$;

REVOKE ALL ON FUNCTION public.v6_project_sync_plan(jsonb), public.v6_project_sync_ack(bigint, jsonb) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION public.v6_project_sync_plan(jsonb), public.v6_project_sync_ack(bigint, jsonb) TO service_role;
