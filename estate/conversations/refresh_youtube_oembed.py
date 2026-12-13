"""W05-M02 keyless refresh (ADR 0005): ask YouTube oEmbed about every video id, one id per request.

GET https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v=<id>&format=json needs no key.
At most 4 requests per second; 429 and 5xx are retried with a wait (Retry-After when given).
200 is recorded as oembed_available, name "<title> · <channel>" cut to 300 characters;
401, 403 or 404 as oembed_unavailable (removed, private or not embeddable). oEmbed gives no duration
and no statistics. Any other answer is counted as an error, not recorded, and retried on the next run.
Ids are the asset ids of ingest_youtube_history.py and refresh_youtube_api.py:
asset:sha256(["youtube","video",id]); observation:sha256([asset, digest, OBSERVED_AT]);
source_ref youtube-oembed; source_digest = sha256 of the response body.
Output: insert-only SQL on stdout (or one file per N videos with --chunk), JSON report on stderr.
STATE_FILE lists the ids already written, one per line. An id is added only once the SQL that
holds it is complete (end of stdout, or chunk file closed), so a new run skips it safely.
On a fatal error or Ctrl-C the videos already fetched are closed in a last unit, then the run exits 1.
Usage: python3 refresh_youtube_oembed.py ids.txt OBSERVED_AT STATE_FILE [--chunk N] [--out-dir DIR] > out.sql
  --chunk N    write DIR/out-0001.sql, out-0002.sql, ... with N videos each (numbering continues after
               the files already in DIR), nothing on stdout.
Test hook: YOUTUBE_OEMBED_FIXTURE=<dir> reads <dir>/<id>.json (200) or <dir>/<id>.404 (404) and
never calls the network.
"""
import argparse, glob, hashlib, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request

OEMBED = "https://www.youtube.com/oembed"
USER_AGENT = "aspace-v6-estate/1.0 (W05-M02 oEmbed metadata refresh; Python urllib)"
MIN_INTERVAL = 0.25  # 4 requests per second at most
RETRY_WAITS = [5, 10, 20, 40, 80, 160]
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
UNAVAILABLE = (401, 403, 404)

def h(obj):
    return hashlib.sha256(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def q(v):
    return "NULL" if v is None else "'" + str(v).replace("\x00", "").replace("'", "''") + "'"

class Fatal(Exception):
    pass

class Fetcher:
    def __init__(self, rep):
        self.rep, self.last = rep, 0.0
        self.fixture = os.environ.get("YOUTUBE_OEMBED_FIXTURE")

    def get(self, vid):
        """Return (status, body bytes)."""
        self.rep["requests"] += 1
        if self.fixture:
            path = os.path.join(self.fixture, vid + ".json")
            if os.path.exists(path):
                return 200, open(path, "rb").read()
            for p in glob.glob(os.path.join(glob.escape(self.fixture), vid + ".[0-9][0-9][0-9]")):
                return int(p[-3:]), open(p, "rb").read()
            raise Fatal(f"no fixture file for {vid}")
        url = OEMBED + "?" + urllib.parse.urlencode({"url": "https://www.youtube.com/watch?v=" + vid, "format": "json"})
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        for attempt in range(len(RETRY_WAITS) + 1):
            wait = time.monotonic() - self.last
            if wait < MIN_INTERVAL:
                time.sleep(MIN_INTERVAL - wait)
            self.last = time.monotonic()
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    return r.status, r.read()
            except urllib.error.HTTPError as e:
                body = e.read()
                if e.code != 429 and e.code < 500:
                    return e.code, body
                retry_after = e.headers.get("Retry-After", "") if e.headers else ""
                problem = f"HTTP {e.code}"
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                retry_after, problem = "", f"network: {e}"
            if attempt == len(RETRY_WAITS):
                raise Fatal(f"{vid}: {problem} after {attempt + 1} attempts")
            self.rep["retries"] += 1
            pause = int(retry_after) if retry_after.isdigit() else RETRY_WAITS[attempt]
            sys.stderr.write(f"{vid}: {problem}, waiting {pause}s\n")
            time.sleep(pause)

def observation(vid, status, body, observed_at):
    a = "asset:" + h(["youtube", "video", vid])
    d = hashlib.sha256(body).hexdigest()
    if status == 200:
        data = json.loads(body)
        title = " ".join(str(data.get("title") or "").split())
        channel = " ".join(str(data.get("author_name") or "").split())
        state, name = "oembed_available", f"{title} · {channel}"[:300]
    else:
        state, name = "oembed_unavailable", f"oEmbed HTTP {status}: removed, private or not embeddable"
    return (f"INSERT INTO aspace_v6.observation(id,asset_id,observed_at,name,state,source_ref,source_digest) VALUES "
            f"({q('observation:' + h([a, d, observed_at]))},{q(a)},{q(observed_at)},{q(name)},{q(state)},{q('youtube-oembed')},{q(d)}) ON CONFLICT DO NOTHING;")

class Sink:
    """Collects the SQL of one unit (a chunk or the whole stdout run) and records its ids once it is complete."""
    def __init__(self, state_path, chunk, out_dir, rep):
        self.state_path, self.chunk, self.out_dir, self.rep = state_path, chunk, out_dir, rep
        self.lines, self.ids = [], []
        nums = [int(m.group(1)) for p in glob.glob(os.path.join(glob.escape(out_dir), "out-*.sql"))
                if (m := re.search(r"out-(\d+)\.sql$", p))]
        self.next_num = max(nums, default=0) + 1

    def add(self, vid, line):
        self.lines.append(line); self.ids.append(vid)
        if self.chunk and len(self.ids) >= self.chunk:
            self.close()

    def close(self):
        if self.chunk and not self.ids:
            return
        text = "\n".join(["-- generated by estate/conversations/refresh_youtube_oembed.py; insert-only", "BEGIN;"] + self.lines + ["COMMIT;"]) + "\n"
        if self.chunk:
            path = os.path.join(self.out_dir, f"out-{self.next_num:04d}.sql")
            with open(path, "x", encoding="utf-8") as f:
                f.write(text); f.flush(); os.fsync(f.fileno())
            self.rep["files"].append(path); self.next_num += 1
        else:
            sys.stdout.write(text); sys.stdout.flush()
        if self.ids:
            with open(self.state_path, "a", encoding="utf-8") as f:
                f.write("".join(v + "\n" for v in self.ids)); f.flush(); os.fsync(f.fileno())
        self.lines, self.ids = [], []

def main():
    ap = argparse.ArgumentParser(description="Keyless YouTube oEmbed refresh (W05-M02, ADR 0005).")
    ap.add_argument("ids"); ap.add_argument("observed_at"); ap.add_argument("state")
    ap.add_argument("--chunk", type=int, default=0, help="write one SQL file every N videos")
    ap.add_argument("--out-dir", default=".", help="folder of the chunk files (default: current folder)")
    a = ap.parse_args()
    if a.chunk < 0:
        ap.error("--chunk must be positive")
    rep = {"ids": 0, "invalid": 0, "already_done": 0, "requests": 0, "retries": 0,
           "available": 0, "unavailable": 0, "errors": {}, "files": [], "stopped": None}
    seen, ids = set(), []
    for line in open(a.ids, encoding="utf-8"):
        vid = line.strip()
        if not vid or vid in seen:
            continue
        seen.add(vid)
        if VIDEO_ID.match(vid):
            ids.append(vid)
        else:
            rep["invalid"] += 1
    rep["ids"] = len(seen)
    done = set(l.strip() for l in open(a.state, encoding="utf-8")) if os.path.exists(a.state) else set()
    todo = [v for v in ids if v not in done]
    rep["already_done"] = len(ids) - len(todo)
    if a.chunk:
        os.makedirs(a.out_dir, exist_ok=True)
    fetch, sink = Fetcher(rep), Sink(a.state, a.chunk, a.out_dir, rep)
    try:
        for vid in todo:
            status, body = fetch.get(vid)
            try:
                line = observation(vid, status, body, a.observed_at) if status == 200 or status in UNAVAILABLE else None
            except ValueError:
                status, line = "bad_json", None
            if line is None:
                rep["errors"][str(status)] = rep["errors"].get(str(status), 0) + 1
                continue
            rep["available" if status == 200 else "unavailable"] += 1
            sink.add(vid, line)
    except (Fatal, KeyboardInterrupt) as e:
        rep["stopped"] = str(e) or "interrupted"
    sink.close()
    sys.stderr.write(json.dumps(rep) + "\n")
    sys.exit(1 if rep["stopped"] else 0)

if __name__ == "__main__":
    main()
