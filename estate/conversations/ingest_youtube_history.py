"""W05-M02: every unique video of the YouTube watch-history Takeout gets a metadata row,
and every entry without a usable video gets a justified status.

Input: the owner's watch-history table as CSV with the header
Index,Date_ISO,Date_Brute,Titre_Video,URL_Video,ID_Video,Nom_Chaine,URL_Chaine,ID_Chaine,Statut
(Date_ISO is local time in America/New_York). Titles and names stay in the source: the SQL keeps
only ids, dates, counts and digests.

- asset youtube/video/<id> kind video; one observation at the last watch, name
  "watched N time(s), first YYYY-MM-DD", state takeout_metadata (title and channel present) or
  takeout_metadata_no_channel, source_ref <source>#rows <first>..<last>, digest = sha256 of all its rows;
- asset youtube/channel/<id> kind channel, relation video published_by channel (observed);
- an entry with no video id gets asset youtube/<scope>/entry:<index> kind watch_entry and state
  unavailable_removed_or_private (Statut says so), not_a_video_ad_redirect (google.com/url),
  not_a_video_community_post (/post/), not_a_video_external_link (another site, ads), or unclassified (counted, makes the run fail);
- one coverage row, 'partial' (writer policy), whose limitation gives the counts.
Usage: python3 ingest_youtube_history.py history.csv SOURCE_REF EXPORT_DATE OBSERVED_AT > out.sql 2> report.json
"""
import csv, hashlib, json, sys
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo

NY, UTC = ZoneInfo("America/New_York"), ZoneInfo("UTC")
BATCH = 500

def h(obj):
    return hashlib.sha256(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def aid(p, s, n):
    return "asset:" + h([p, s, n])

def q(v):
    return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"

def utc(local):
    return datetime.strptime(local, "%Y-%m-%d %H:%M:%S").replace(tzinfo=NY).astimezone(UTC).isoformat()

class Out:
    def __init__(self):
        self.lines, self.buf = [], defaultdict(list)
    def add(self, table, cols, vals):
        self.buf[(table, cols)].append("(" + ",".join(vals) + ")")
    def flush(self, table, cols):
        # Buffered until the end so assets always land before the rows that reference them.
        rows = self.buf.pop((table, cols), [])
        for i in range(0, len(rows), BATCH):
            self.lines.append(f"INSERT INTO aspace_v6.{table}({cols}) VALUES\n" + ",\n".join(rows[i:i + BATCH]) + "\nON CONFLICT DO NOTHING;")
    def flush_all(self, order):
        for key in order:
            for k in [k for k in list(self.buf) if k[0] == key]:
                self.flush(*k)

A = "id,provider,scope,native_id,identity_quality,kind"
O = "id,asset_id,observed_at,name,state,source_ref,source_digest"
R = "id,from_id,to_id,predicate,status,source_ref"

def main(path, source, export, observed_at):
    rows = list(csv.DictReader(open(path, encoding="utf-8", newline="")))
    scope = f"takeout:{export}"
    vids = defaultdict(list)
    report = {"rows": len(rows), "unique_videos": 0, "no_channel": 0, "channels": 0, "entries_without_video": {}}
    out = Out()
    for r in rows:
        if r["ID_Video"]:
            vids[r["ID_Video"]].append(r)
            continue
        url = r["URL_Video"]
        if r["Statut"] != "Actif":
            state = "unavailable_removed_or_private"
        elif url.startswith("https://www.google.com/url"):
            state = "not_a_video_ad_redirect"
        elif "/post/" in url:
            state = "not_a_video_community_post"
        elif url.startswith("https://") and not url.split("/")[2].endswith("youtube.com"):
            state = "not_a_video_external_link"
        else:
            state = "unclassified"
        report["entries_without_video"][state] = report["entries_without_video"].get(state, 0) + 1
        e = aid("youtube", scope, f"entry:{r['Index']}")
        out.add("asset", A, [q(e), "'youtube'", q(scope), q("entry:" + r["Index"]), "'name_locator_provisional'", "'watch_entry'"])
        out.add("observation", O, [q("observation:" + h([e, state])), q(e), q(utc(r["Date_ISO"])), q("takeout entry " + r["Index"]), q(state), q(f"{source}#row {r['Index']}"), q(h([r[k] for k in sorted(r)]))])
    channels = set()
    for vid, rs in vids.items():
        rs.sort(key=lambda r: r["Date_ISO"])
        chan = next((r["ID_Chaine"] for r in rs if r["ID_Chaine"]), "")
        state = "takeout_metadata" if chan and any(r["Titre_Video"] for r in rs) else "takeout_metadata_no_channel"
        if state.endswith("no_channel"):
            report["no_channel"] += 1
        v = aid("youtube", "video", vid)
        idx = sorted(int(r["Index"]) for r in rs)
        digest = h([[r[k] for k in sorted(r)] for r in rs])
        out.add("asset", A, [q(v), "'youtube'", "'video'", q(vid), "'native_id'", "'video'"])
        out.add("observation", O, [q("observation:" + h([v, digest])), q(v), q(utc(rs[-1]["Date_ISO"])), q(f"watched {len(rs)} time(s), first {rs[0]['Date_ISO'][:10]}"), q(state), q(f"{source}#rows {idx[0]}..{idx[-1]}"), q(digest)])
        if chan:
            c = aid("youtube", "channel", chan)
            if chan not in channels:
                channels.add(chan)
                out.add("asset", A, [q(c), "'youtube'", "'channel'", q(chan), "'native_id'", "'channel'"])
            out.add("asset_relation", R, [q("relation:" + h([v, "published_by", c])), q(v), q(c), "'published_by'", "'observed'", q(source)])
    out.flush_all(["asset", "observation", "asset_relation"])
    report["unique_videos"], report["channels"] = len(vids), len(channels)
    ew = report["entries_without_video"]
    clean = "unclassified" not in ew
    lim = (f"{len(rows)} watch entries; {len(vids)} unique videos with a metadata row from the Takeout "
           f"({report['no_channel']} without channel id); {len(channels)} channels; entries without a video: "
           + ", ".join(f"{k} {v}" for k, v in sorted(ew.items()))
           + "; live refresh through the YouTube Data API (batches of 50) not run yet")
    out.lines.append(f"INSERT INTO aspace_v6.coverage(id,scope,status,limitation,source_ref,observed_at) VALUES ({q('coverage:' + h(['youtube', scope, observed_at]))},{q('youtube:' + scope)},'partial',{q(lim)},{q(source)},{q(observed_at)}) ON CONFLICT DO NOTHING;")
    sys.stdout.write("-- generated by estate/conversations/ingest_youtube_history.py; idempotent, insert-only\nBEGIN;\n" + "\n".join(out.lines) + "\nCOMMIT;\n")
    report["checks_passed"] = clean
    sys.stderr.write(json.dumps(report, indent=1) + "\n")
    sys.exit(0 if clean else 1)

if __name__ == "__main__":
    main(*sys.argv[1:5])
