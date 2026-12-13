\set ON_ERROR_STOP on
-- W09-M02 et W01-M03 (ADR 0003) : répétition du tirage GitHub sans jeton et sans réseau.
-- Si pg_net manque, le test crée un faux schéma net (file de requêtes et table des réponses).
-- Si pg_net est là, rien ne part non plus : pg_net n'envoie qu'après COMMIT et le test finit par ROLLBACK.
-- Les réponses de GitHub sont fausses et écrites à la main dans net._http_response. Données synthétiques seulement.
BEGIN;
DO $fake$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pg_net') AND to_regclass('net._http_response') IS NULL THEN
    EXECUTE 'CREATE SCHEMA net';
    EXECUTE 'CREATE TABLE net.http_request_queue(id bigserial PRIMARY KEY, method text NOT NULL, url text NOT NULL,
               headers jsonb NOT NULL, body bytea, timeout_milliseconds integer NOT NULL)';
    EXECUTE 'CREATE UNLOGGED TABLE net._http_response(id bigint, status_code integer, content_type text, headers jsonb,
               content text, timed_out boolean, error_msg text, created timestamptz NOT NULL DEFAULT now())';
    EXECUTE $f$
      CREATE FUNCTION net.http_get(url text, params jsonb DEFAULT '{}', headers jsonb DEFAULT '{}',
                                   timeout_milliseconds integer DEFAULT 5000)
      RETURNS bigint LANGUAGE sql AS $g$
        INSERT INTO net.http_request_queue(method, url, headers, timeout_milliseconds)
        SELECT 'GET', url || coalesce('?' || (SELECT string_agg(key || '=' || value, '&' ORDER BY key)
                                              FROM jsonb_each_text(params)), ''), headers, timeout_milliseconds
        RETURNING id
      $g$ $f$;
    RAISE NOTICE 'pg_net absent : faux schéma net créé pour le test';
  END IF;
END
$fake$;
\ir ../../workgraph/autoclose.sql
\ir ../../workgraph/github_pull.sql

-- Missions synthétiques : W09-M99 prête pour la clôture ; quelques états pour les issues.
INSERT INTO aspace_v6.mission(id, front_id, title, owner_agent, wave, acceptance, needs_go)
VALUES ('V6-W09-M99', 'V6-W09', 'Synthetic autoclose mission', 'muse', 0, 'Synthetic fixture only', false);
UPDATE aspace_v6.mission SET state = 'ready'   WHERE id = 'V6-W09-M99';
UPDATE aspace_v6.mission SET state = 'running' WHERE id = 'V6-W01-M01';                -- sans prérequis
UPDATE aspace_v6.mission SET state = 'review'  WHERE id IN ('V6-W02-M01', 'V6-W01-M02', 'V6-W08-M01');
-- V6-W01-M02 dépend de V6-W01-M01, qui n'est pas terminée : un retour à running sera refusé.

-- Écrit une fausse réponse pour la dernière requête en attente d'un type donné.
CREATE FUNCTION pg_temp.respond(p_kind text, p_status integer, p_content text, p_headers jsonb DEFAULT '{}',
                                p_timed_out boolean DEFAULT false)
RETURNS void LANGUAGE sql AS $r$
  INSERT INTO net._http_response(id, status_code, content_type, headers, content, timed_out, error_msg)
  SELECT request_id, p_status, 'application/json', p_headers, p_content, p_timed_out,
         CASE WHEN p_timed_out THEN 'Timeout of 10000 ms reached' END
    FROM aspace_v6.github_pull_run WHERE kind = p_kind AND outcome IS NULL ORDER BY id DESC LIMIT 1
$r$;
-- Une issue synthétique au format de l'API REST de GitHub.
CREATE FUNCTION pg_temp.issue(p_number integer, p_state text, p_labels text[], p_minutes integer, p_pr boolean DEFAULT false)
RETURNS jsonb LANGUAGE sql AS $i$
  SELECT jsonb_build_object('number', p_number, 'state', p_state,
           'updated_at', to_char((clock_timestamp() + make_interval(mins => p_minutes)) AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
           'labels', (SELECT coalesce(jsonb_agg(jsonb_build_object('name', l)), '[]'::jsonb) FROM unnest(p_labels) l))
         || CASE WHEN p_pr THEN '{"pull_request": {}}'::jsonb ELSE '{}'::jsonb END
$i$;
CREATE FUNCTION pg_temp.wf_run(p_id bigint)
RETURNS text LANGUAGE sql AS $w$
  SELECT jsonb_build_object('total_count', 1, 'workflow_runs', jsonb_build_array(jsonb_build_object(
           'id', p_id, 'head_sha', repeat('a', 40), 'head_branch', 'main', 'status', 'completed',
           'conclusion', 'success', 'path', '.github/workflows/w09-autoclose.yml')))::text
$w$;

DO $test$
DECLARE r jsonb; n int; s1 timestamptz; s2 timestamptz; digest text; quota jsonb;
BEGIN
  quota := jsonb_build_object('X-RateLimit-Remaining', '58',
                              'X-RateLimit-Reset', extract(epoch FROM clock_timestamp() + interval '30 seconds')::bigint::text);

  -- 1. Premier passage : deux GET, sans jeton, avec User-Agent et Accept.
  r := aspace_v6.v6_github_pull_request();
  IF jsonb_array_length(r->'requested') <> 2
     OR (SELECT count(*) FROM aspace_v6.github_pull_run WHERE outcome IS NULL) <> 2 THEN
    RAISE EXCEPTION 'T1 %', r;
  END IF;
  IF EXISTS (SELECT 1 FROM net.http_request_queue q JOIN aspace_v6.github_pull_run p ON p.request_id = q.id
              WHERE q.method <> 'GET'
                 OR EXISTS (SELECT 1 FROM jsonb_object_keys(q.headers) k WHERE lower(k) IN ('authorization', 'cookie'))
                 OR q.headers->>'User-Agent' IS NULL OR q.headers->>'Accept' <> 'application/vnd.github+json'
                 OR q.url !~ '^https://api\.github\.com/repos/Amdkn/Aspace-OS-V6-Amadeus-Neo/')
     OR NOT EXISTS (SELECT 1 FROM net.http_request_queue WHERE url LIKE '%/actions/workflows/w09-autoclose.yml/runs?%branch=main%status=success%')
     OR NOT EXISTS (SELECT 1 FROM net.http_request_queue WHERE url LIKE '%/issues?%since=%state=all%') THEN
    RAISE EXCEPTION 'T1 requêtes non conformes';
  END IF;
  RAISE NOTICE 'OK T1 deux GET non authentifiés (User-Agent, Accept), identifiants gardés';

  -- 2. Réponses pas encore arrivées : on n'empile pas d'autres requêtes.
  r := aspace_v6.v6_github_pull_request();
  IF r->>'skipped' IS DISTINCT FROM 'pending' OR (SELECT count(*) FROM aspace_v6.github_pull_run) <> 2 THEN
    RAISE EXCEPTION 'T2 %', r;
  END IF;
  RAISE NOTICE 'OK T2 pas de nouvelle requête tant que les réponses manquent';

  -- 3. Réponses : une exécution réussie nouvelle, et des issues.
  PERFORM pg_temp.respond('workflow_run', 200, pg_temp.wf_run(9001), quota);
  PERFORM pg_temp.respond('issues', 200, jsonb_build_array(
      pg_temp.issue(1, 'closed', ARRAY['mission:V6-W01-M01', 'state:running'], 1),   -- running -> review
      pg_temp.issue(2, 'closed', ARRAY['mission:V6-W02-M01'], 2),                     -- mission en review : rien
      pg_temp.issue(3, 'closed', ARRAY['mission:V6-W03-M02'], 3, true),               -- demande de fusion : ignorée
      pg_temp.issue(4, 'closed', ARRAY['mission:V6-W03-M02'], 4),                     -- mission en capture : rien
      pg_temp.issue(5, 'closed', ARRAY['mission:V6-W04-M01', 'mission:V6-W04-M02'], 5), -- deux missions : ignorée
      pg_temp.issue(6, 'closed', ARRAY['mission:V6-W01-M02'], 6),                     -- mission en review : rien
      pg_temp.issue(7, 'open',   ARRAY['mission:V6-W08-M01'], 7),                     -- première vue ouverte : rien
      pg_temp.issue(8, 'closed', ARRAY['mission:V6-W09-M42'], 8)                      -- mission inconnue
    )::text, quota);
  r := aspace_v6.v6_github_pull_apply();
  IF (r->>'applied')::int <> 2 THEN RAISE EXCEPTION 'T3 %', r; END IF;
  digest := encode(sha256(convert_to('9001|' || repeat('a', 40) || '|success', 'UTF8')), 'hex');
  IF (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W09-M99') <> 'done'
     OR NOT EXISTS (SELECT 1 FROM aspace_v6.mission_receipt WHERE mission_id = 'V6-W09-M99' AND verified_by = 'ci'
                     AND evidence_url = 'https://github.com/Amdkn/Aspace-OS-V6-Amadeus-Neo/actions/runs/9001'
                     AND evidence_sha256 = digest) THEN
    RAISE EXCEPTION 'T3 clôture %', r;
  END IF;
  RAISE NOTICE 'OK T3 exécution réussie nouvelle : W09-M99 done, reçu ci, URL publique, SHA-256 (pgcrypto) vérifiée';

  IF (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W01-M01') <> 'review'
     OR (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W02-M01') <> 'review'
     OR (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W03-M02') <> 'capture'
     OR (SELECT state FROM aspace_v6.mission WHERE id IN ('V6-W04-M01')) <> 'capture'
     OR (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W08-M01') <> 'review'
     OR EXISTS (SELECT 1 FROM aspace_v6.github_issue_seen WHERE issue_number IN (3, 5, 8))
     OR (SELECT count(*) FROM aspace_v6.github_issue_seen) <> 5 THEN
    RAISE EXCEPTION 'T4 issues %', r;
  END IF;
  RAISE NOTICE 'OK T4 issue fermée : running -> review ; autres cas sans effet (PR, deux étiquettes, mission inconnue)';

  -- 5. Deuxième passage : le curseur avance ; la même exécution n'est pas rejouée ; réouvertures.
  -- Entre-temps, W03-M02 (issue n° 4 déjà vue fermée) passe à running côté Supabase.
  UPDATE aspace_v6.mission SET state = 'running' WHERE id = 'V6-W03-M02';
  s1 := (SELECT (detail->>'next_since')::timestamptz FROM aspace_v6.github_pull_run WHERE kind = 'issues' AND outcome = 'applied');
  r := aspace_v6.v6_github_pull_request();
  s2 := (SELECT since FROM aspace_v6.github_pull_run WHERE kind = 'issues' AND outcome IS NULL);
  IF jsonb_array_length(r->'requested') <> 2 OR date_trunc('second', s1) IS DISTINCT FROM s2 THEN
    RAISE EXCEPTION 'T5 curseur % / % / %', s1, s2, r;
  END IF;
  PERFORM pg_temp.respond('workflow_run', 200, pg_temp.wf_run(9001), quota);
  PERFORM pg_temp.respond('issues', 200, jsonb_build_array(
      pg_temp.issue(1, 'closed', ARRAY['mission:V6-W01-M01', 'state:review'], 11),   -- étiquette changée seulement
      pg_temp.issue(2, 'open',   ARRAY['mission:V6-W02-M01'], 12),                    -- rouverte : review -> running
      pg_temp.issue(4, 'closed', ARRAY['mission:V6-W03-M02', 'state:running'], 12),   -- déjà fermée : pas une fermeture
      pg_temp.issue(6, 'open',   ARRAY['mission:V6-W01-M02'], 13),                    -- rouverte, prérequis non terminé
      pg_temp.issue(7, 'open',   ARRAY['mission:V6-W08-M01', 'state:review'], 14)     -- mise à jour sans réouverture
    )::text, quota);
  r := aspace_v6.v6_github_pull_apply();
  IF (SELECT count(*) FROM aspace_v6.mission_receipt WHERE mission_id = 'V6-W09-M99') <> 1
     OR (SELECT count(*) FROM aspace_v6.github_autoclose_run) <> 1
     OR NOT (r->'autoclose' @> '[{"action":"already_seen","run_id":9001}]') THEN
    RAISE EXCEPTION 'T5 exécution rejouée %', r;
  END IF;
  RAISE NOTICE 'OK T5 curseur since avancé, exécution déjà vue non rejouée (un seul reçu)';

  IF (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W01-M01') <> 'review'
     OR (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W02-M01') <> 'running'
     OR (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W01-M02') <> 'review'
     OR (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W08-M01') <> 'review'
     OR (SELECT state FROM aspace_v6.mission WHERE id = 'V6-W03-M02') <> 'running'
     OR NOT (r->'issues' @> '[{"action":"pulled","mission_id":"V6-W02-M01","state":"running"}]')
     OR NOT (r->'issues' @> '[{"action":"refused","mission_id":"V6-W01-M02"}]') THEN
    RAISE EXCEPTION 'T6 réouvertures %', r;
  END IF;
  RAISE NOTICE 'OK T6 issue rouverte : review -> running ; prérequis non terminé refusé ; mise à jour d''une issue déjà fermée ou ouverte sans effet';

  -- 7. GitHub limite : 403 sans date (repris au passage suivant), 429 avec Retry-After (pause).
  r := aspace_v6.v6_github_pull_request();
  IF jsonb_array_length(r->'requested') <> 2 THEN RAISE EXCEPTION 'T7 envoi %', r; END IF;
  s1 := (SELECT since FROM aspace_v6.github_pull_run WHERE kind = 'issues' AND outcome IS NULL);
  PERFORM pg_temp.respond('workflow_run', 403, '{"message":"API rate limit exceeded"}');
  PERFORM pg_temp.respond('issues', 429, '{"message":"secondary rate limit"}', '{"retry-after":"120"}');
  r := aspace_v6.v6_github_pull_apply();
  IF (r->>'rate_limited')::int <> 2 THEN RAISE EXCEPTION 'T7 %', r; END IF;
  r := aspace_v6.v6_github_pull_request();
  IF r->>'skipped' IS DISTINCT FROM 'rate_limited' THEN RAISE EXCEPTION 'T7 pause ignorée %', r; END IF;
  -- La pause est passée : le passage suivant reprend, avec le même curseur.
  UPDATE aspace_v6.github_pull_run SET retry_after = clock_timestamp() - interval '1 second' WHERE retry_after IS NOT NULL;
  r := aspace_v6.v6_github_pull_request();
  s2 := (SELECT since FROM aspace_v6.github_pull_run WHERE kind = 'issues' AND outcome IS NULL);
  IF jsonb_array_length(r->'requested') <> 2 OR s1 IS DISTINCT FROM s2 THEN RAISE EXCEPTION 'T7 reprise % %', s1, s2; END IF;
  RAISE NOTICE 'OK T7 403 et 429 notés, pause respectée, repris au passage suivant avec le même curseur';

  -- 8. Quota presque épuisé : les passages s'espacent. Délai dépassé : noté comme tel.
  PERFORM pg_temp.respond('workflow_run', 200, pg_temp.wf_run(9002),
           jsonb_build_object('x-ratelimit-remaining', '10',
                              'x-ratelimit-reset', extract(epoch FROM clock_timestamp() + interval '1 hour')::bigint::text));
  PERFORM pg_temp.respond('issues', NULL, NULL, '{}', true);
  r := aspace_v6.v6_github_pull_request();
  IF r->>'skipped' IS DISTINCT FROM 'paced'
     OR NOT (r->'applied'->'autoclose' @> '[{"action":"autoclose","run_id":9002,"result":{"result":"already_done"}}]')
     OR (SELECT outcome FROM aspace_v6.github_pull_run WHERE kind = 'issues' ORDER BY id DESC LIMIT 1) <> 'timeout'
     OR (SELECT count(*) FROM aspace_v6.mission_receipt WHERE mission_id = 'V6-W09-M99') <> 1 THEN
    RAISE EXCEPTION 'T8 %', r;
  END IF;
  INSERT INTO aspace_v6.github_pull_run(kind, request_id, requested_at) VALUES ('workflow_run', -1, clock_timestamp() - interval '10 minutes');
  PERFORM aspace_v6.v6_github_pull_apply();
  IF (SELECT outcome FROM aspace_v6.github_pull_run WHERE request_id = -1) <> 'no_response' THEN RAISE EXCEPTION 'T8 sans réponse'; END IF;
  RAISE NOTICE 'OK T8 quota bas : passage espacé ; délai et absence de réponse notés ; mission déjà close sans second reçu';
END
$test$;

-- 9. Jamais done par une issue ; journal des transitions ; droits.
DO $check$
BEGIN
  IF (SELECT string_agg(coalesce(old_state, '') || '>' || new_state, ',' ORDER BY id) FROM aspace_v6.mission_event
       WHERE mission_id = 'V6-W01-M01' AND event_type = 'state_changed') <> 'capture>running,running>review'
     OR (SELECT string_agg(coalesce(old_state, '') || '>' || new_state, ',' ORDER BY id) FROM aspace_v6.mission_event
       WHERE mission_id = 'V6-W02-M01' AND event_type = 'state_changed') <> 'capture>review,review>running'
     OR EXISTS (SELECT 1 FROM aspace_v6.mission WHERE state = 'done' AND id <> 'V6-W09-M99')
     OR has_function_privilege('anon', 'aspace_v6.v6_github_pull_request()', 'EXECUTE')
     OR has_function_privilege('authenticated', 'aspace_v6.v6_github_pull_apply()', 'EXECUTE')
     OR has_function_privilege('service_role', 'aspace_v6.v6_github_pull_apply()', 'EXECUTE')
     OR has_table_privilege('anon', 'aspace_v6.github_pull_run', 'SELECT')
     OR has_table_privilege('service_role', 'aspace_v6.github_issue_seen', 'SELECT') THEN
    RAISE EXCEPTION 'T9 journal ou droits';
  END IF;
  RAISE NOTICE 'OK T9 aucune mission done par une issue, transitions journalisées, fonctions et tables fermées';
  RAISE NOTICE 'OK W09-M02-PULL tirage GitHub sans jeton : clôture par exécution réussie, issues fermées et rouvertes, reprise après 403 et 429';
END
$check$;
ROLLBACK;
