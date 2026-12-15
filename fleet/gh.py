"""Petit client REST GitHub pour les scripts de flotte de V6 (ADR 0031). Aucune dépendance."""
import json, os, time, urllib.error, urllib.request

API = os.environ.get("GITHUB_API_URL", "https://api.github.com")


class Err(Exception):
    def __init__(self, status, body):
        super().__init__(f"{status}: {body[:300]}")
        self.status, self.body = status, body


def call(method, path, body=None, token=None):
    token = token or os.environ["GITHUB_TOKEN"]
    url = path if path.startswith("http") else f"{API}/{path.lstrip('/')}"
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "aspace-v6-fleet"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read().decode() or "null"
                return json.loads(raw), r.headers
        except urllib.error.HTTPError as e:
            if e.code in (502, 503, 504) and attempt < 2:
                time.sleep(5 * (attempt + 1)); continue
            raise Err(e.code, e.read().decode(errors="replace"))


def get(path, token=None):
    return call("GET", path, token=token)[0]


def pages(path, token=None):
    sep = "&" if "?" in path else "?"
    out, n = [], 1
    while True:
        chunk = get(f"{path}{sep}per_page=100&page={n}", token)
        if isinstance(chunk, dict):
            chunk = chunk.get("repositories") or chunk.get("check_runs") or []
        out += chunk
        if len(chunk) < 100:
            return out
        n += 1
