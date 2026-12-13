"""W02-M03 : peuple les graphes knowledge, capability, authority et evidence depuis un dépôt Git, à un commit figé.

Chaque fait vient d'un fichier lu au commit donné (ou de l'objet commit lui-même), jamais d'une saisie :
- knowledge  : docs/adr/NNNN-*.md. Nœud `architecture_decision` ; relations `supersedes` (« Remplace : ADR n »,
               « remplacée par l'ADR n »), `amends` (« Amende : ADR n »), `applies_to` (« Mission(s) : Wnn-Mnn »).
- capability : estate/stap/candidates*.json. Nœud `stap_capability` (mode, niveau, cible, licence) ;
               relation `stap_candidate_of` vers le dépôt V6.
- authority  : .github/workflows/*.yml (bloc `permissions:` du jeton) et les entrées authority de
               estate/ontology/graphs_w02_public.json (ruleset de main, relation `governs`).
- evidence   : commits ancêtres du commit figé dont le titre nomme une mission. Nœud `mission_commit` ;
               relation `evidences` vers la mission, au statut `hypothesis` : un message de commit est une
               preuve candidate, pas un reçu jugé (ADR 0012).

Provenance : le source_ref de chaque nœud et de chaque relation est un permalien GitHub au commit figé
(blob/<sha>/<chemin> ou commit/<sha>). Pour chaque permalien, une observation porte le même source_ref et le
SHA-256 des octets lus (source_digest). Le schéma STAP-001 suffit : aucune colonne ni migration nouvelle.
Identités d'actifs : règle W03 (`asset:` + sha256 du JSON [provider, scope, native_id]).
SQL en ajout seul, idempotent (ON CONFLICT DO NOTHING), entre BEGIN et COMMIT. Statuts autorisés au rôle
d'écriture seulement (observed pour les nœuds) : rien n'est auto-certifié `verified`.

Usage : python3 -I estate/ontology/graphs_sources.py --repo . --commit <sha> --out chemin.sql
        [--slug Amdkn/Aspace-OS-V6-Amadeus-Neo] [--repo-id 1493262659] [--observed-at ISO]
Bibliothèque standard seulement.
"""
import argparse, hashlib, json, re, subprocess, sys

ADR_FILE = re.compile(r"^docs/adr/(\d{4})-[^/]+\.md$")
MISSION = re.compile(r"\b(?:V6-)?W(0[1-9]|10)-M(\d{2})((?:/M\d{2})*)")


def h(obj):
    return hashlib.sha256(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def aid(p, s, n):
    return "asset:" + h([p, s, n])


def q(v):
    return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True).stdout


def missions_in(text):
    """Identifiants V6-Wnn-Mnn cités ; « W09-M01/M02 » vaut deux missions."""
    found = []
    for m in MISSION.finditer(text):
        for num in [m.group(2)] + re.findall(r"/M(\d{2})", m.group(3)):
            mid = f"V6-W{m.group(1)}-M{num}"
            if mid not in found:
                found.append(mid)
    return found


def workflow_permissions(text):
    """Bloc `permissions:` de niveau workflow : None s'il manque, sinon sa valeur ('{}', 'read-all', 'contents: read, ...')."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = re.match(r"^permissions:\s*([^#]*?)\s*(#.*)?$", line)
        if not m:
            continue
        if m.group(1):
            return m.group(1)
        scopes = []
        for nxt in lines[i + 1:]:
            if not nxt.strip() or nxt.lstrip().startswith("#"):
                continue
            if not nxt.startswith((" ", "\t")):
                break
            k = re.match(r"^\s+([a-z-]+):\s*([a-z-]+)", nxt)
            if k:
                scopes.append(f"{k.group(1)}: {k.group(2)}")
        return ", ".join(scopes)
    return None


def token_predicate(perms):
    if perms is None:
        return "token_default_scope_on"
    if perms.replace(" ", "") == "{}":
        return "token_without_scope_on"
    if "write" in perms:
        return "token_can_write"
    return "token_can_read"


class Emitter:
    def __init__(self, at):
        self.at, self.lines, self.seen = at, [], set()

    def _add(self, key, line):
        if key not in self.seen:
            self.seen.add(key)
            self.lines.append(line)

    def asset(self, p, s, n, kind):
        i = aid(p, s, n)
        self._add(i, f"INSERT INTO aspace_v6.asset(id,provider,scope,native_id,identity_quality,kind) VALUES ({q(i)},{q(p)},{q(s)},{q(n)},'native_id',{q(kind)}) ON CONFLICT DO NOTHING;")
        return i

    def observe(self, asset_id, name, state, src):
        ref, digest = src
        oid = "observation:" + h([asset_id, self.at, digest])
        self._add(oid, f"INSERT INTO aspace_v6.observation(id,asset_id,observed_at,name,state,source_ref,source_digest) VALUES ({q(oid)},{q(asset_id)},{q(self.at)},{q(name)},{q(state)},{q(ref)},{q(digest)}) ON CONFLICT DO NOTHING;")

    def node(self, graph, kind, asset_id, label, src):
        nid = f"{graph}:{kind}:" + h([asset_id])[:16]
        self._add(nid, f"INSERT INTO aspace_v6.graph_node(id,graph,asset_id,kind,label,status,source_ref,evidence_ref) VALUES ({q(nid)},{q(graph)},{q(asset_id)},{q(kind)},{q(label)},'observed',{q(src[0])},NULL) ON CONFLICT DO NOTHING;")

    def relation(self, a, pred, b, status, src):
        rid = "relation:" + h([a, pred, b])
        self._add(rid, f"INSERT INTO aspace_v6.asset_relation(id,from_id,to_id,predicate,status,source_ref) VALUES ({q(rid)},{q(a)},{q(b)},{q(pred)},{q(status)},{q(src[0])}) ON CONFLICT DO NOTHING;")

    def coverage(self, scope, limitation, ref):
        cid = "coverage:" + h([scope, self.at])
        self._add(cid, f"INSERT INTO aspace_v6.coverage(id,scope,status,limitation,source_ref,observed_at) VALUES ({q(cid)},{q(scope)},'partial',{q(limitation)},{q(ref)},{q(self.at)}) ON CONFLICT DO NOTHING;")


def collect(repo, commit, slug, repo_id, observed_at=None):
    commit = git(repo, "rev-parse", "--verify", commit + "^{commit}").decode().strip()
    at = observed_at or git(repo, "show", "-s", "--format=%cI", commit).decode().strip()
    owner = slug.split("/")[0]
    files = git(repo, "ls-tree", "-r", "--name-only", commit).decode().splitlines()
    e = Emitter(at)
    counts = {"knowledge": 0, "capability": 0, "authority": 0, "evidence": 0}

    def blob(path):
        data = git(repo, "cat-file", "blob", f"{commit}:{path}")
        return data, (f"https://github.com/{slug}/blob/{commit}/{path}", hashlib.sha256(data).hexdigest())

    def path_asset(path, src):
        a = e.asset("github", slug, "path:" + path, "source_file")
        e.observe(a, path, "commit " + commit[:7], src)
        return a

    def mission_asset(mid, src):
        a = e.asset("aspace_v6", "mission", mid, "mission")
        e.observe(a, mid, None, src)
        return a

    raw_head = git(repo, "cat-file", "commit", commit)
    head_src = (f"https://github.com/{slug}/commit/{commit}", hashlib.sha256(raw_head).hexdigest())
    repo_asset = e.asset("github", owner, repo_id, "repository")
    e.observe(repo_asset, slug, None, head_src)

    # knowledge : décisions d'architecture et leurs liens déclarés en en-tête.
    adrs = {}
    for path in sorted(f for f in files if ADR_FILE.match(f)):
        data, src = blob(path)
        text = data.decode("utf-8")
        adrs[ADR_FILE.match(path).group(1)] = (path, text, src, path_asset(path, src))
    for num, (path, text, src, a) in adrs.items():
        title = text.splitlines()[0].lstrip("# ").strip() if text else path
        head = next((l for l in text.splitlines() if re.match(r"^Date\s*:", l)), "")
        fields = {}
        for part in head.split("·"):
            if ":" in part:
                k, v = part.split(":", 1)
                fields[k.strip().lower()] = v.strip()
        statut = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", fields.get("statut", "non déclaré"))
        e.node("knowledge", "architecture_decision", a, f"{title} (statut : {statut})", src)
        counts["knowledge"] += 1
        links = [(a, "supersedes", n) for n in re.findall(r"\d{4}", fields.get("remplace", ""))]
        links += [(a, "amends", n) for n in re.findall(r"\d{4}", fields.get("amende", ""))]
        by = re.search(r"remplacée par l['’]\[?ADR (\d{4})", fields.get("statut", ""))
        if by and by.group(1) in adrs:
            e.relation(adrs[by.group(1)][3], "supersedes", a, "observed", src)
        for frm, pred, n in links:
            if n in adrs:
                e.relation(frm, pred, adrs[n][3], "observed", src)
            else:
                print(f"avertissement : {path} cite l'ADR {n}, absente au commit", file=sys.stderr)
        for mid in missions_in(fields.get("missions", "") + " " + fields.get("mission", "")):
            e.relation(a, "applies_to", mission_asset(mid, src), "observed", src)

    # capability : passeports STAP des candidats.
    for path in sorted(f for f in files if re.match(r"^estate/stap/candidates[^/]*\.json$", f)):
        data, src = blob(path)
        path_asset(path, src)
        for k in json.loads(data)["candidates"]:
            p, s, n, name = k["asset"]
            a = e.asset(p, s, n, "repository")
            e.observe(a, name, None, src)
            lic = k.get("code_license") or "non confirmée"
            e.node("capability", "stap_capability", a,
                   f"{k['key']} : passeport STAP, mode {k['mode']}, niveau L{k['current_level']} vers cible L{k['target_level']}, licence {lic}", src)
            e.relation(a, "stap_candidate_of", repo_asset, "observed", src)
            counts["capability"] += 1

    # authority : droits du jeton de chaque workflow.
    for path in sorted(f for f in files if re.match(r"^\.github/workflows/[^/]+\.ya?ml$", f)):
        data, src = blob(path)
        text = data.decode("utf-8")
        a = path_asset(path, src)
        perms = workflow_permissions(text)
        m = re.search(r"^name:\s*(.+?)\s*$", text, re.M)
        wname = m.group(1).strip("'\"") if m else path
        label = (f"Workflow « {wname} » : jeton {perms}" if perms is not None
                 else f"Workflow « {wname} » : aucun bloc permissions, droits par défaut du dépôt")
        e.node("authority", "workflow_token_permissions", a, label, src)
        e.relation(a, token_predicate(perms), repo_asset, "observed", src)
        counts["authority"] += 1

    # authority : entrées relevées sur l'API GitHub et versionnées (ruleset de main).
    if "estate/ontology/graphs_w02_public.json" in files:
        data, src = blob("estate/ontology/graphs_w02_public.json")
        path_asset("estate/ontology/graphs_w02_public.json", src)
        for ent in json.loads(data)["entries"]:
            if ent["node"]["graph"] != "authority":
                continue
            x, to = ent["asset"], ent["relation"]["to"]
            a = e.asset(x["provider"], x["scope"], x["native_id"], x["kind"])
            e.observe(a, x["name"], x.get("state"), src)
            b = e.asset(to["provider"], to["scope"], to["native_id"], to["kind"])
            e.observe(b, to["name"], to.get("state"), src)
            e.node("authority", ent["node"]["kind"], a, ent["node"]["label"] + " (relevé : " + ent["node"]["source_ref"] + ")", src)
            e.relation(a, ent["relation"]["predicate"], b, "observed", src)
            counts["authority"] += 1

    # evidence : commits dont le titre nomme une mission.
    for sha in git(repo, "rev-list", commit).decode().split():
        raw = git(repo, "cat-file", "commit", sha)
        msg = raw.split(b"\n\n", 1)[1].decode("utf-8", "replace") if b"\n\n" in raw else ""
        subject = msg.splitlines()[0].strip() if msg.strip() else ""
        ids = missions_in(subject)
        if not ids:
            continue
        src = (f"https://github.com/{slug}/commit/{sha}", hashlib.sha256(raw).hexdigest())
        c = e.asset("github", slug, "commit:" + sha, "commit")
        e.observe(c, subject[:200], "commit", src)
        e.node("evidence", "mission_commit", c, f"Commit {sha[:7]} « {subject[:160]} » cite {', '.join(ids)}", src)
        for mid in ids:
            e.relation(c, "evidences", mission_asset(mid, src), "hypothesis", src)
        counts["evidence"] += 1

    e.coverage(f"github:{slug}:w02-m03-graphs@{commit[:12]}",
               "Graphes tirés des fichiers publics du dépôt au commit figé : ADR, candidats STAP, workflows, relevé du ruleset, "
               "titres de commits. Hors champ : knowledge privé (Notion, registre), reçus de mission en base, "
               "résultats de benchmark non versionnés. Les relations evidences restent des hypothèses à juger.",
               head_src[0])
    return commit, at, counts, e.lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--commit", default="HEAD")
    ap.add_argument("--slug", default="Amdkn/Aspace-OS-V6-Amadeus-Neo")
    ap.add_argument("--repo-id", default="1493262659", help="identifiant GitHub natif du dépôt (cf. graphs_w02_public.json)")
    ap.add_argument("--observed-at", default=None, help="par défaut : date de commit du commit figé")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    commit, at, counts, lines = collect(a.repo, a.commit, a.slug, a.repo_id, a.observed_at)
    missing = [g for g, n in counts.items() if n == 0]
    if missing:
        print("erreur : graphe sans nœud : " + ", ".join(missing), file=sys.stderr)
        return 1
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(f"-- generated by estate/ontology/graphs_sources.py ; {a.slug} @ {commit} ; observed_at {at}\n")
        f.write("-- idempotent, insert-only\nBEGIN;\n" + "\n".join(lines) + "\nCOMMIT;\n")
    print(json.dumps({"commit": commit, "observed_at": at, "nodes": counts, "statements": len(lines)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
