-- W09-M02 et W01-M03 (ADR 0003) : Supabase tire l'API publique de GitHub, sans aucun jeton.
-- Le dépôt V6 est public : ses exécutions d'Actions et ses issues se lisent sans authentification.
--   aspace_v6.v6_github_pull_request() : envoie deux GET avec pg_net (dernière exécution réussie
--     du workflow de preuve sur main ; issues modifiées depuis le dernier passage) et garde les
--     identifiants de requête dans aspace_v6.github_pull_run.
--   aspace_v6.v6_github_pull_apply() : lit les réponses dans net._http_response et les applique.
--     (a) exécution réussie nouvelle : public.v6_autoclose, une seule fois par exécution ;
--     (b) issue fermée portant mission:<ID> : la mission passe de running à review (jamais à done,
--         done exige un reçu) ; issue rouverte : la mission revient de review à running.
--     Un 403 ou un 429 de GitHub est noté et repris au passage suivant.
-- Limite de GitHub sans jeton : 60 requêtes par heure et par adresse. Chaque passage coûte deux requêtes.
-- La fonction de requête lit le reste du quota dans les en-têtes et espace d'elle-même les passages
-- (au plus deux requêtes par minute restante avant la remise à zéro).
-- Prérequis : extensions pg_net et pg_cron (Supabase), pgcrypto dans le schéma extensions.

CREATE SCHEMA IF NOT EXISTS extensions;
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;

-- Réglages publics : dépôt, workflow de preuve, mission close par ce workflow. Une seule ligne.
CREATE TABLE aspace_v6.github_pull_config (
  singleton          boolean PRIMARY KEY DEFAULT true CHECK (singleton),
  repository         text NOT NULL CHECK (repository ~ '^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$'),
  workflow_file      text NOT NULL CHECK (workflow_file ~ '^[A-Za-z0-9_.-]+\.ya?ml$'),
  branch             text NOT NULL CHECK (branch ~ '^[A-Za-z0-9_./-]+$'),
  autoclose_mission  text NOT NULL CHECK (autoclose_mission ~ '^V6-W(0[1-9]|10)-M[0-9]{2}$')
);
INSERT INTO aspace_v6.github_pull_config(repository, workflow_file, branch, autoclose_mission)
VALUES ('Amdkn/Aspace-OS-V6-Amadeus-Neo', 'w09-autoclose.yml', 'main', 'V6-W09-M99');

-- Une ligne par GET envoyé. outcome reste vide tant que la réponse n'est pas lue.
CREATE TABLE aspace_v6.github_pull_run (
  id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  kind                 text NOT NULL CHECK (kind IN ('workflow_run', 'issues')),
  request_id           bigint NOT NULL UNIQUE,
  since                timestamptz,
  requested_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
  applied_at           timestamptz,
  status_code          integer,
  outcome              text CHECK (outcome IN ('applied', 'rate_limited', 'http_error', 'timeout', 'no_response')),
  retry_after          timestamptz,
  ratelimit_remaining  integer,
  ratelimit_reset      timestamptz,
  detail               jsonb,
  CHECK ((outcome IS NULL) = (applied_at IS NULL)),
  CHECK (kind = 'issues' OR since IS NULL)
);

-- Une exécution de workflow n'est traitée qu'une fois, qu'elle ait clos la mission ou non.
CREATE TABLE aspace_v6.github_autoclose_run (
  run_id           bigint PRIMARY KEY,
  head_sha         text NOT NULL CHECK (head_sha ~ '^[0-9a-f]{40}$'),
  conclusion       text NOT NULL,
  mission_id       text NOT NULL,
  evidence_url     text NOT NULL CHECK (evidence_url ~ '^https://github\.com/'),
  evidence_sha256  text NOT NULL CHECK (evidence_sha256 ~ '^[0-9a-f]{64}$'),
  result           jsonb,
  error            text,
  seen_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
  CHECK ((result IS NULL) <> (error IS NULL))
);

-- Dernier état vu de chaque issue : on n'agit que sur un vrai changement (ouverte -> fermée, fermée -> ouverte),
-- pas sur une simple mise à jour d'étiquette ou de titre.
CREATE TABLE aspace_v6.github_issue_seen (
  issue_number      integer PRIMARY KEY,
  mission_id        text NOT NULL,
  issue_state       text NOT NULL CHECK (issue_state IN ('open', 'closed')),
  issue_updated_at  timestamptz NOT NULL,
  seen_at           timestamptz NOT NULL DEFAULT clock_timestamp()
);

ALTER TABLE aspace_v6.github_pull_config   ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.github_pull_run      ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.github_autoclose_run ENABLE ROW LEVEL SECURITY;
ALTER TABLE aspace_v6.github_issue_seen    ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON aspace_v6.github_pull_config, aspace_v6.github_pull_run,
              aspace_v6.github_autoclose_run, aspace_v6.github_issue_seen
  FROM PUBLIC, anon, authenticated, service_role;

-- En-tête HTTP sans tenir compte de la casse (HTTP/2 les envoie en minuscules).
CREATE FUNCTION aspace_v6.github_header(h jsonb, name text)
RETURNS text LANGUAGE sql IMMUTABLE SET search_path = '' AS $h$
  SELECT e.value FROM jsonb_each_text(coalesce(h, '{}'::jsonb)) e WHERE lower(e.key) = lower(name) LIMIT 1;
$h$;

CREATE FUNCTION aspace_v6.v6_github_pull_apply()
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $apply$
DECLARE
  cfg record; r record; resp record; body jsonb; wr jsonb; it jsonb;
  remaining integer; reset_at timestamptz; wait timestamptz; retry text;
  wf_run bigint; sha text; digest text; evidence text; close_result jsonb; failure text;
  labels text[]; mid text; m_state text; prev text; new_state text; moved boolean; next_since timestamptz;
  actions jsonb; summary jsonb := jsonb_build_object('applied', 0, 'rate_limited', 0, 'failed', 0, 'waiting', 0,
                                                   'autoclose', '[]'::jsonb, 'issues', '[]'::jsonb);
BEGIN
  SELECT * INTO cfg FROM aspace_v6.github_pull_config;
  IF NOT FOUND THEN RAISE EXCEPTION 'configuration github_pull absente'; END IF;

  FOR r IN SELECT * FROM aspace_v6.github_pull_run WHERE outcome IS NULL ORDER BY id FOR UPDATE SKIP LOCKED LOOP
    SELECT * INTO resp FROM net._http_response WHERE id = r.request_id;
    IF NOT FOUND THEN
      IF r.requested_at < clock_timestamp() - interval '5 minutes' THEN
        UPDATE aspace_v6.github_pull_run SET outcome = 'no_response', applied_at = clock_timestamp() WHERE id = r.id;
        summary := jsonb_set(summary, '{failed}', to_jsonb((summary->>'failed')::int + 1));
      ELSE
        summary := jsonb_set(summary, '{waiting}', to_jsonb((summary->>'waiting')::int + 1));
      END IF;
      CONTINUE;
    END IF;

    -- Quota restant, lu dans les en-têtes de chaque réponse.
    remaining := NULL; reset_at := NULL;
    IF aspace_v6.github_header(resp.headers, 'x-ratelimit-remaining') ~ '^[0-9]{1,6}$' THEN
      remaining := aspace_v6.github_header(resp.headers, 'x-ratelimit-remaining')::integer;
    END IF;
    IF aspace_v6.github_header(resp.headers, 'x-ratelimit-reset') ~ '^[0-9]{1,12}$' THEN
      reset_at := to_timestamp(aspace_v6.github_header(resp.headers, 'x-ratelimit-reset')::bigint);
    END IF;

    IF resp.timed_out OR resp.status_code IS NULL THEN
      UPDATE aspace_v6.github_pull_run
         SET outcome = 'timeout', applied_at = clock_timestamp(),
             detail = jsonb_build_object('error', left(coalesce(resp.error_msg, 'pas de code HTTP'), 200))
       WHERE id = r.id;
      summary := jsonb_set(summary, '{failed}', to_jsonb((summary->>'failed')::int + 1));
      CONTINUE;
    END IF;

    IF resp.status_code IN (403, 429) THEN
      -- Noté, puis repris : au passage suivant, ou à l'heure que GitHub donne.
      wait := NULL;
      retry := aspace_v6.github_header(resp.headers, 'retry-after');
      IF retry ~ '^[0-9]{1,5}$' THEN
        wait := clock_timestamp() + make_interval(secs => retry::integer);
      ELSIF remaining = 0 AND reset_at IS NOT NULL THEN
        wait := reset_at;
      END IF;
      UPDATE aspace_v6.github_pull_run
         SET outcome = 'rate_limited', applied_at = clock_timestamp(), status_code = resp.status_code,
             retry_after = wait, ratelimit_remaining = remaining, ratelimit_reset = reset_at,
             detail = jsonb_build_object('body', left(coalesce(resp.content, ''), 200))
       WHERE id = r.id;
      summary := jsonb_set(summary, '{rate_limited}', to_jsonb((summary->>'rate_limited')::int + 1));
      CONTINUE;
    END IF;

    IF resp.status_code <> 200 THEN
      UPDATE aspace_v6.github_pull_run
         SET outcome = 'http_error', applied_at = clock_timestamp(), status_code = resp.status_code,
             ratelimit_remaining = remaining, ratelimit_reset = reset_at,
             detail = jsonb_build_object('body', left(coalesce(resp.content, ''), 200))
       WHERE id = r.id;
      summary := jsonb_set(summary, '{failed}', to_jsonb((summary->>'failed')::int + 1));
      CONTINUE;
    END IF;

    BEGIN
      body := resp.content::jsonb;
    EXCEPTION WHEN OTHERS THEN
      body := NULL;
    END;

    IF r.kind = 'workflow_run' THEN
      -- (a) Dernière exécution réussie du workflow de preuve sur la branche principale.
      actions := '[]'::jsonb;
      wr := body->'workflow_runs'->0;
      IF wr IS NULL THEN
        actions := actions || jsonb_build_object('action', 'none', 'reason', 'aucune exécution réussie');
      ELSIF coalesce(wr->>'id', '') !~ '^[1-9][0-9]{0,18}$'
            OR coalesce(wr->>'head_sha', '') !~ '^[0-9a-f]{40}$'
            OR wr->>'conclusion' IS DISTINCT FROM 'success'
            OR wr->>'head_branch' IS DISTINCT FROM cfg.branch
            OR wr->>'path' IS DISTINCT FROM '.github/workflows/' || cfg.workflow_file THEN
        actions := actions || jsonb_build_object('action', 'ignored', 'reason', 'exécution hors critères',
                                                 'run_id', wr->'id');
      ELSE
        wf_run := (wr->>'id')::bigint;
        sha := wr->>'head_sha';
        IF EXISTS (SELECT 1 FROM aspace_v6.github_autoclose_run a WHERE a.run_id = wf_run) THEN
          actions := actions || jsonb_build_object('action', 'already_seen', 'run_id', wf_run);
        ELSE
          -- L'URL est construite ici à partir du dépôt configuré, pas recopiée de la réponse.
          evidence := 'https://github.com/' || cfg.repository || '/actions/runs/' || wf_run;
          digest := encode(extensions.digest(wf_run::text || '|' || sha || '|' || (wr->>'conclusion'), 'sha256'), 'hex');
          close_result := NULL; failure := NULL;
          BEGIN
            close_result := public.v6_autoclose(cfg.autoclose_mission, evidence, digest);
          EXCEPTION WHEN OTHERS THEN
            failure := left(SQLERRM, 200);
          END;
          INSERT INTO aspace_v6.github_autoclose_run(run_id, head_sha, conclusion, mission_id, evidence_url,
                                                     evidence_sha256, result, error)
          VALUES (wf_run, sha, wr->>'conclusion', cfg.autoclose_mission, evidence, digest, close_result, failure);
          actions := actions || jsonb_build_object('action', CASE WHEN failure IS NULL THEN 'autoclose' ELSE 'refused' END,
                                                   'run_id', wf_run, 'mission_id', cfg.autoclose_mission,
                                                   'result', close_result, 'reason', failure);
        END IF;
      END IF;
      summary := jsonb_set(summary, '{autoclose}', (summary->'autoclose') || actions);
      UPDATE aspace_v6.github_pull_run
         SET outcome = 'applied', applied_at = clock_timestamp(), status_code = 200,
             ratelimit_remaining = remaining, ratelimit_reset = reset_at, detail = jsonb_build_object('actions', actions)
       WHERE id = r.id;

    ELSE
      -- (b) Issues modifiées depuis le dernier passage, dans l'ordre des mises à jour.
      actions := '[]'::jsonb;
      next_since := r.since;
      IF jsonb_typeof(body) = 'array' THEN
        FOR it IN SELECT x FROM jsonb_array_elements(body) x ORDER BY x->>'updated_at', (x->>'number') LOOP
          IF coalesce(it->>'updated_at', '') !~ '^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$' THEN CONTINUE; END IF;
          next_since := greatest(next_since, (it->>'updated_at')::timestamptz);
          IF it ? 'pull_request' OR coalesce(it->>'number', '') !~ '^[1-9][0-9]{0,8}$'
             OR coalesce(it->>'state', '') NOT IN ('open', 'closed') THEN
            CONTINUE;
          END IF;
          SELECT array_agg(substr(l->>'name', 9)) INTO labels
            FROM jsonb_array_elements(coalesce(it->'labels', '[]'::jsonb)) l
           WHERE l->>'name' ~ '^mission:V6-W(0[1-9]|10)-M[0-9]{2}$';
          IF coalesce(array_length(labels, 1), 0) <> 1 THEN CONTINUE; END IF;
          mid := labels[1];
          SELECT state INTO m_state FROM aspace_v6.mission WHERE id = mid FOR UPDATE;
          IF NOT FOUND THEN
            actions := actions || jsonb_build_object('action', 'ignored', 'issue', it->'number', 'mission_id', mid,
                                                     'reason', 'pas de mission avec cet identifiant');
            CONTINUE;
          END IF;
          SELECT issue_state INTO prev FROM aspace_v6.github_issue_seen WHERE issue_number = (it->>'number')::integer;
          new_state := NULL;
          -- Première vue fermée, ou ouverte -> fermée : c'est une fermeture. Fermée -> ouverte : une réouverture.
          -- Une simple mise à jour (titre, étiquette) ne change rien.
          moved := (it->>'state' = 'closed' AND prev IS DISTINCT FROM 'closed') OR (it->>'state' = 'open' AND prev = 'closed');
          IF moved AND it->>'state' = 'closed' AND m_state = 'running' THEN
            new_state := 'review';   -- fermée : running -> review seulement ; done reste réservé au reçu
          ELSIF moved AND it->>'state' = 'open' AND m_state = 'review' THEN
            new_state := 'running';  -- rouverte : review -> running seulement
          END IF;
          IF new_state IS NOT NULL THEN
            failure := NULL;
            BEGIN
              UPDATE aspace_v6.mission SET state = new_state WHERE id = mid;
            EXCEPTION WHEN OTHERS THEN
              failure := left(SQLERRM, 200);
            END;
            actions := actions || jsonb_build_object('action', CASE WHEN failure IS NULL THEN 'pulled' ELSE 'refused' END,
                                                     'issue', it->'number', 'mission_id', mid, 'from', m_state,
                                                     'state', new_state, 'reason', failure);
          ELSIF moved THEN
            actions := actions || jsonb_build_object('action', 'ignored', 'issue', it->'number', 'mission_id', mid,
                                                     'issue_state', it->>'state', 'mission_state', m_state);
          END IF;
          INSERT INTO aspace_v6.github_issue_seen(issue_number, mission_id, issue_state, issue_updated_at)
          VALUES ((it->>'number')::integer, mid, it->>'state', (it->>'updated_at')::timestamptz)
          ON CONFLICT (issue_number) DO UPDATE
            SET mission_id = excluded.mission_id, issue_state = excluded.issue_state,
                issue_updated_at = excluded.issue_updated_at, seen_at = clock_timestamp();
        END LOOP;
      END IF;
      summary := jsonb_set(summary, '{issues}', (summary->'issues') || actions);
      UPDATE aspace_v6.github_pull_run
         SET outcome = 'applied', applied_at = clock_timestamp(), status_code = 200,
             ratelimit_remaining = remaining, ratelimit_reset = reset_at,
             detail = jsonb_build_object('next_since', next_since, 'actions', actions)
       WHERE id = r.id;
    END IF;
    summary := jsonb_set(summary, '{applied}', to_jsonb((summary->>'applied')::int + 1));
  END LOOP;
  RETURN summary;
END
$apply$;

CREATE FUNCTION aspace_v6.v6_github_pull_request()
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path = '' AS $request$
DECLARE
  cfg record; applied jsonb; pause timestamptz; quota record; since timestamptz;
  api text; hdr jsonb; wf bigint; iss bigint;
BEGIN
  -- Un seul passage à la fois.
  PERFORM pg_advisory_xact_lock(hashtext('aspace_v6.github_pull'));
  SELECT * INTO cfg FROM aspace_v6.github_pull_config;
  IF NOT FOUND THEN RAISE EXCEPTION 'configuration github_pull absente'; END IF;

  -- On lit d'abord les réponses déjà arrivées : le quota et le curseur sont alors à jour.
  applied := aspace_v6.v6_github_pull_apply();

  IF EXISTS (SELECT 1 FROM aspace_v6.github_pull_run WHERE outcome IS NULL) THEN
    RETURN jsonb_build_object('skipped', 'pending', 'applied', applied);
  END IF;

  -- GitHub a demandé d'attendre (403 ou 429 avec une heure de reprise).
  SELECT max(retry_after) INTO pause FROM aspace_v6.github_pull_run WHERE retry_after > clock_timestamp();
  IF pause IS NOT NULL THEN
    RETURN jsonb_build_object('skipped', 'rate_limited', 'until', pause, 'applied', applied);
  END IF;

  -- Rythme : on garde au moins une requête par minute restante avant la remise à zéro du quota.
  SELECT ratelimit_remaining, ratelimit_reset INTO quota FROM aspace_v6.github_pull_run
   WHERE ratelimit_remaining IS NOT NULL AND ratelimit_reset IS NOT NULL ORDER BY id DESC LIMIT 1;
  IF FOUND AND quota.ratelimit_reset > clock_timestamp()
     AND quota.ratelimit_remaining < 2 + floor(extract(epoch FROM quota.ratelimit_reset - clock_timestamp()) / 60) THEN
    RETURN jsonb_build_object('skipped', 'paced', 'remaining', quota.ratelimit_remaining,
                              'reset', quota.ratelimit_reset, 'applied', applied);
  END IF;

  api := 'https://api.github.com/repos/' || cfg.repository;
  hdr := jsonb_build_object('User-Agent', 'aspace-v6-github-pull',
                            'Accept', 'application/vnd.github+json',
                            'X-GitHub-Api-Version', '2022-11-28');

  wf := net.http_get(
    url := api || '/actions/workflows/' || cfg.workflow_file || '/runs',
    params := jsonb_build_object('branch', cfg.branch, 'status', 'success', 'per_page', '1',
                                 'exclude_pull_requests', 'true'),
    headers := hdr, timeout_milliseconds := 10000);
  INSERT INTO aspace_v6.github_pull_run(kind, request_id) VALUES ('workflow_run', wf);

  -- Curseur : la date de mise à jour la plus récente déjà lue (incluse, le traitement est idempotent).
  SELECT max((detail->>'next_since')::timestamptz) INTO since FROM aspace_v6.github_pull_run
   WHERE kind = 'issues' AND outcome = 'applied';
  since := coalesce(since, clock_timestamp() - interval '1 day');
  iss := net.http_get(
    url := api || '/issues',
    params := jsonb_build_object('state', 'all', 'since', to_char(since AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
                                 'sort', 'updated', 'direction', 'asc', 'per_page', '100'),
    headers := hdr, timeout_milliseconds := 10000);
  INSERT INTO aspace_v6.github_pull_run(kind, request_id, since) VALUES ('issues', iss, since);

  RETURN jsonb_build_object('requested', jsonb_build_array(wf, iss), 'since', since, 'applied', applied);
END
$request$;

-- Seuls le propriétaire et pg_cron exécutent ces fonctions.
REVOKE ALL ON FUNCTION aspace_v6.github_header(jsonb, text), aspace_v6.v6_github_pull_apply(),
                       aspace_v6.v6_github_pull_request()
  FROM PUBLIC, anon, authenticated, service_role;

-- Tâches pg_cron, une par minute, prêtes à appliquer (lot de GO, après ce fichier et autoclose.sql) :
-- CREATE EXTENSION IF NOT EXISTS pg_net;
-- CREATE EXTENSION IF NOT EXISTS pg_cron;
-- Toutes les trois minutes (ADR 0003 amendé) : deux GET par passage, 40 requêtes par heure sans jeton, sous la limite de 60.
-- SELECT cron.schedule('v6-github-pull-request', '*/3 * * * *', $$SELECT aspace_v6.v6_github_pull_request()$$);
-- SELECT cron.schedule('v6-github-pull-apply',   '1-59/3 * * * *', $$SELECT aspace_v6.v6_github_pull_apply()$$);
