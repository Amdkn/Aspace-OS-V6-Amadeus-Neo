#!/usr/bin/env python3
"""Autopilote de flotte de V6 (ADR 0031), lancé dans chaque dépôt par .github/workflows/v6-autopilot.yml.

Pour chaque PR ouverte d'une branche du dépôt vers la branche par défaut :
  1. sort si le dépôt est gelé ou exclu dans governance/fleet.json de V6 ;
  2. attend que le dernier commit ait au moins quiet_minutes (le travail en cours n'est pas happé) ;
  3. passe la porte GO de V6 (ADR 0030) ; si un GO manque, un seul commentaire par commit, rien d'autre ;
  4. exige des vérifications terminées sans échec et aucun conflit ;
  5. sort la PR du brouillon, la met à jour si elle est en retard, puis la fusionne en fixant le commit vu ;
  6. la branche fusionnée est supprimée par le réglage du dépôt, sinon ici, et seulement après fusion.
Ne ferme jamais une PR, ne touche jamais aux PR venues de forks.
"""
import datetime as dt, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, "governance"))
import gh  # noqa: E402
import go_gate  # noqa: E402

BAD = {"failure", "timed_out", "cancelled", "action_required", "startup_failure", "stale"}


def note(msg):
    print(msg, flush=True)
    s = os.environ.get("GITHUB_STEP_SUMMARY")
    if s:
        with open(s, "a", encoding="utf-8") as f:
            f.write(f"- {msg}\n")


def age_minutes(iso):
    t = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return (dt.datetime.now(dt.timezone.utc) - t).total_seconds() / 60


def checks_green(repo, sha, own_run):
    runs = gh.pages(f"repos/{repo}/commits/{sha}/check-runs?filter=latest")
    for r in runs:
        if str(r.get("details_url", "")).find(f"/runs/{own_run}/") >= 0:
            continue
        if r["status"] != "completed":
            return False, f"vérification « {r['name']} » en cours"
        if r["conclusion"] in BAD:
            return False, f"vérification « {r['name']} » : {r['conclusion']}"
    st = gh.get(f"repos/{repo}/commits/{sha}/status")
    if st.get("total_count", 0) and st["state"] != "success":
        return False, f"statut combiné : {st['state']}"
    return True, f"{len(runs)} vérification(s) au vert"


def go_gate_ok(repo, n, sha, owner):
    files = gh.pages(f"repos/{repo}/pulls/{n}/files")
    events = gh.pages(f"repos/{repo}/issues/{n}/events")
    v = go_gate.verdict(files, events, owner)
    if v["may_auto_merge"]:
        return True
    mark = f"<!-- go-gate:{sha} -->"
    comments = gh.pages(f"repos/{repo}/issues/{n}/comments")
    if not any(mark in (c.get("body") or "") for c in comments):
        why = "\n".join(sorted({f"- {h['label']} : `{h['file']}`" for h in v["hits"]}))
        gh.call("POST", f"repos/{repo}/issues/{n}/comments", {"body": (
            f"{mark}\nCette PR touche ce qui demande le GO d'Amadeus (porte GO de V6, ADR 0030) :\n{why}\n\n"
            f"L'autopilote V6 ne la fusionnera qu'après le libellé `{v['go_label']}` posé par Amadeus.")})
    return False


def ready(node_id):
    q = "mutation($id:ID!){markPullRequestReadyForReview(input:{pullRequestId:$id}){clientMutationId}}"
    gh.call("POST", "graphql", {"query": q, "variables": {"id": node_id}})


def merge(repo, n, sha, methods):
    last = None
    for m in methods:
        try:
            gh.call("PUT", f"repos/{repo}/pulls/{n}/merge", {"merge_method": m, "sha": sha})
            return m
        except gh.Err as e:
            last = e
            if e.status != 405:
                break
    raise last


def prune(repo, pr, default):
    ref = pr["head"]["ref"]
    if ref == default or pr["head"]["repo"]["full_name"] != repo:
        return
    try:
        b = gh.get(f"repos/{repo}/branches/{ref}")
    except gh.Err:
        return  # déjà supprimée par le réglage du dépôt
    if b.get("protected") or b["commit"]["sha"] != pr["head"]["sha"]:
        return  # quelqu'un a poussé depuis : on garde
    still_open = [p for p in gh.pages(f"repos/{repo}/pulls?state=open&head={repo.split('/')[0]}:{ref}")]
    if still_open:
        return
    gh.call("DELETE", f"repos/{repo}/git/refs/heads/{ref}")
    note(f"branche `{ref}` supprimée après fusion")


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    own_run = os.environ.get("GITHUB_RUN_ID", "-")
    cfg = json.load(open(os.path.join(ROOT, "governance", "fleet.json"), encoding="utf-8"))
    name = repo.split("/", 1)[1]
    if name in cfg["frozen"]["repos"] or name in cfg["excluded"]["repos"]:
        note(f"{repo} est gelé dans V6 (governance/fleet.json) : aucune fusion automatique.")
        return
    info = gh.get(f"repos/{repo}")
    default, owner = info["default_branch"], cfg["owner"]
    methods = [m for m in cfg["merge_methods"] if info.get(f"allow_{m}_merge", True)] or ["merge"]
    prs = gh.pages(f"repos/{repo}/pulls?state=open&base={default}")
    if not prs:
        note(f"{repo} : aucune PR ouverte vers `{default}`.")
    for p in prs:
        n, sha = p["number"], p["head"]["sha"]
        tag = f"PR #{n}"
        if not p["head"].get("repo") or p["head"]["repo"]["full_name"] != repo:
            note(f"{tag} vient d'un fork : laissée à Amadeus."); continue
        commit = gh.get(f"repos/{repo}/commits/{sha}")
        mins = age_minutes(commit["commit"]["committer"]["date"])
        if mins < cfg["quiet_minutes"]:
            note(f"{tag} : dernier commit il y a {int(mins)} min, on attend {cfg['quiet_minutes']} min."); continue
        if not go_gate_ok(repo, n, sha, owner):
            note(f"{tag} attend le GO d'Amadeus."); continue
        ok, why = checks_green(repo, sha, own_run)
        if not ok:
            note(f"{tag} : {why}."); continue
        full = gh.get(f"repos/{repo}/pulls/{n}")
        if full["mergeable"] is None:
            note(f"{tag} : GitHub calcule encore les conflits, prochain passage."); continue
        if not full["mergeable"] or full["mergeable_state"] == "dirty":
            note(f"{tag} : conflit avec `{default}`, laissée telle quelle."); continue
        if full["mergeable_state"] == "behind":
            try:
                gh.call("PUT", f"repos/{repo}/pulls/{n}/update-branch", {"expected_head_sha": sha})
                note(f"{tag} : mise à jour depuis `{default}`, fusion au prochain passage vert.")
            except gh.Err as e:
                note(f"{tag} : mise à jour impossible ({e.status}).")
            continue
        if full["draft"]:
            try:
                ready(full["node_id"]); note(f"{tag} sortie du brouillon.")
            except gh.Err as e:
                note(f"{tag} : sortie du brouillon impossible ({e.status})."); continue
        if full["mergeable_state"] == "blocked" and not full["draft"]:
            note(f"{tag} : bloquée par une règle du dépôt."); continue
        try:
            m = merge(repo, n, sha, methods)
        except gh.Err as e:
            note(f"{tag} : fusion refusée ({e.status})."); continue
        note(f"{tag} fusionnée ({m}) dans `{default}`.")
        prune(repo, full, default)
    # Branches de PR déjà fusionnées qui traînent encore (fusion à la main, réglage absent) : même règle.
    for p in gh.get(f"repos/{repo}/pulls?state=closed&sort=updated&direction=desc&per_page=100"):
        if p.get("merged_at") and p["head"].get("repo") and p["head"]["repo"]["full_name"] == repo:
            try:
                prune(repo, p, default)
            except gh.Err as e:
                note(f"branche `{p['head']['ref']}` gardée ({e.status}).")


if __name__ == "__main__":
    main()
