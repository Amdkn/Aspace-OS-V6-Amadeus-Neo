#!/usr/bin/env python3
"""Synchronisation de flotte de V6 (ADR 0031) : applique les règles de V6 à tous les dépôts d'Amdkn, actuels et futurs.

Avec le secret FLEET_TOKEN (jeton d'Amadeus, jamais lu par un agent), pour chaque dépôt possédé, non archivé :
  - réglages : suppression des branches fusionnées, fusion auto permise, mise à jour des branches permise ;
  - dépôts publics hors forks : ensemble de règles « Règles V6 — branche principale » (pas d'effacement ni
    de réécriture de la branche par défaut) ;
  - hors forks, hors gelés, hors V6 : pose de .github/workflows/v6-autopilot.yml s'il manque, et le réactive
    si GitHub l'a mis en veille.
Sans le jeton : passe à blanc sur les dépôts publics et écrit l'écart dans le résumé du job.
Tout est réversible : chaque réglage se rebascule, chaque fichier se supprime, chaque ensemble de règles se retire.
"""
import base64, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gh  # noqa: E402

CFG = json.load(open(os.path.join(ROOT, "governance", "fleet.json"), encoding="utf-8"))
RULESET = json.load(open(os.path.join(HERE, "ruleset.json"), encoding="utf-8"))
TEMPLATE = open(os.path.join(HERE, "caller-template.yml"), encoding="utf-8").read()
lines = []


def out(msg):
    print(msg, flush=True)
    lines.append(msg)


def caller_for(repo):
    cron = CFG["caller_cron"]["private" if repo["private"] else "public"]
    return TEMPLATE.replace("__CRON__", cron)


def sync(repo, token, write):
    full, name = repo["full_name"], repo["name"]
    repo = {**repo, **gh.get(f"repos/{full}", token)}  # la liste ne donne pas les réglages de fusion
    did = []
    want = {k: v for k, v in CFG["settings"].items() if repo.get(k) is not v and k in repo}
    if want:
        did.append("réglages " + ", ".join(want))
        if write:
            gh.call("PATCH", f"repos/{full}", want, token)
    if repo.get("size", 1) == 0 and not repo.get("fork"):
        out(f"| {name} | {'; '.join(did) or 'à jour'} | dépôt vide |")
        return
    if not repo["private"] and not repo.get("fork") and name != CFG["home"]:
        have = gh.pages(f"repos/{full}/rulesets", token)
        if not any(r["name"] == CFG["ruleset_name"] for r in have):
            did.append("règles de branche")
            if write:
                gh.call("POST", f"repos/{full}/rulesets", RULESET, token)
    frozen = name in CFG["frozen"]["repos"] or name in CFG["excluded"]["repos"]
    if not repo.get("fork") and not frozen and name != CFG["home"]:
        path = CFG["caller_path"]
        try:
            cur = gh.get(f"repos/{full}/contents/{path}?ref={repo['default_branch']}", token)
            if cur and "workflow_dispatch" in base64.b64decode(cur["content"]).decode():
                wf = gh.get(f"repos/{full}/actions/workflows/v6-autopilot.yml", token)
                if wf.get("state", "").startswith("disabled") and wf["state"] != "disabled_manually":
                    did.append("autopilote réactivé")
                    if write:
                        gh.call("PUT", f"repos/{full}/actions/workflows/v6-autopilot.yml/enable", None, token)
        except gh.Err as e:
            if e.status != 404:
                raise
            did.append("autopilote posé")
            if write:
                body = base64.b64encode(caller_for(repo).encode()).decode()
                gh.call("PUT", f"repos/{full}/contents/{path}", {
                    "message": "Autopilote V6 : fusion des PR vertes, nettoyage des branches (ADR 0031 de V6)",
                    "content": body, "branch": repo["default_branch"]}, token)
    tags = [t for t, c in (("fork", repo.get("fork")), ("gelé", frozen), ("privé", repo["private"])) if c]
    out(f"| {name} | {'; '.join(did) or 'à jour'} | {', '.join(tags)} |")


def main():
    token = os.environ.get("FLEET_TOKEN") or ""
    write = bool(token) and os.environ.get("DRY_RUN", "false") != "true"
    owner = CFG["owner"]
    if token:
        repos = [r for r in gh.pages("user/repos?affiliation=owner", token) if r["owner"]["login"] == owner]
    else:
        token = os.environ["GITHUB_TOKEN"]
        repos = gh.pages(f"users/{owner}/repos?type=owner", token)
    repos = [r for r in repos if not r.get("archived") and not r.get("disabled")]
    out(f"## Flotte V6 — {len(repos)} dépôts, {'écriture' if write else 'passe à blanc (pas de FLEET_TOKEN)'}\n")
    out("| Dépôt | Action | Note |\n|---|---|---|")
    failed = 0
    for r in sorted(repos, key=lambda r: r["name"].lower()):
        try:
            sync(r, token, write)
        except gh.Err as e:
            failed += 1
            out(f"| {r['name']} | échec {e.status} | |")
    s = os.environ.get("GITHUB_STEP_SUMMARY")
    if s:
        with open(s, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    if failed and write:
        sys.exit(1)


if __name__ == "__main__":
    main()
