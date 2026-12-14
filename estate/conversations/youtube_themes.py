"""W05-M04: theme map of the YouTube watch history (3D world creation, animation, AI).

Each watched video gets zero or more sub-themes from a public, versioned taxonomy
(TAXONOMY_VERSION). The matching runs on the title, locally; the title never leaves the source.

Output SQL (same writer role as W05-M02, ADR 0025):
- one asset aspace/<TAXONOMY_VERSION>/<sub-theme> kind theme per sub-theme of the taxonomy;
- the video asset youtube/video/<id> (ON CONFLICT DO NOTHING, same id as ingest_youtube_history.py);
- one relation video about_theme sub-theme, status 'hypothesis' (a keyword match, not a verdict);
- one coverage row 'partial' whose limitation gives the counts.
stderr gets a JSON report of counts only (no titles, no channel names).

Usage: python3 youtube_themes.py history.csv SOURCE_REF OBSERVED_AT > themes.sql 2> report.json
"""
import csv, hashlib, json, re, sys
from collections import Counter, defaultdict

TAXONOMY_VERSION = "youtube-themes.v1"
BATCH = 500
I = re.I
# (theme, sub-theme, pattern, flags). Themes: 3D (world creation), ANIM, AI, CITE (Madinat), BIZ.
TAXONOMY = [
 ("3D", "blender", r"\bblender\b|\bgeometry nodes\b|\bgeo ?nodes\b", I),
 ("3D", "unreal", r"\bunreal\b|\bUE ?5\b|\bUE ?4\b|\bnanite\b|\blumen\b|\bmetahuman\b|\bPCG\b", 0),
 ("3D", "unity_godot", r"\bunity\b|\bgodot\b", I),
 ("3D", "houdini_procedural", r"\bhoudini\b|\bprocedural\b|\bproc[eé]dural", I),
 ("3D", "worldbuilding", r"world ?building|world creation|cr[eé]ation de monde|open world|\bterrain\b|\blandscape\b|environment art|\benvironment\b|level design|\bbiome", I),
 ("3D", "dcc_sculpt", r"\bmaya\b|cinema ?4d|\bC4D\b|\bzbrush\b|\bsubstance\b|\b3ds ?max\b|marvelous designer|nomad sculpt|\bsculpt", I),
 ("3D", "splat_nerf_scan", r"gaussian splat|\bsplat|\bnerf\b|photogramm|3d scan|lidar|polycam", I),
 ("3D", "3d_general", r"\b3[dD]\b|low ?poly|\bmodeling\b|\bmodelling\b|mod[eé]lisation|\brender(ing)?\b|\bshaders?\b|\btexturing\b|\bvoxel", 0),
 ("3D", "game_dev", r"game ?dev|gamedev|indie game|jeu vid[eé]o|video game|game design|\bmy game\b", I),
 ("ANIM", "animation", r"\banimat|\banim[eé]", I),
 ("ANIM", "rigging_mocap", r"\brig(ging)?\b|motion capture|\bmocap\b|cascadeur|\bkeyframe|inverse kinematic|move\.ai|rokoko|plask", I),
 ("ANIM", "2d_motion", r"\b2D\b|after effects|motion design|motion graphics|\brive\b|spine 2d|toon boom|\bmoho\b|procreate dreams|frame by frame", I),
 ("ANIM", "stylized_anime", r"\banime\b|ghibli|arcane|spider-?verse|stylized|stylis[eé]|cel ?shad|\bnpr\b|cartoon|dessin anim", I),
 ("ANIM", "film_story", r"short film|court[- ]m[eé]trage|storyboard|\bcinematic|filmmaking|\bvfx\b|\bcgi\b|pixar|disney|dreamworks|animated (film|series)|previs", I),
 ("ANIM", "character_design", r"character design|concept art|art bible|art style|character art|creature design|turnaround|design de personnage", I),
 ("AI", "llm_chat", r"chat ?gpt|\bgpt-?\d|\bopenai\b|\bclaude\b|\banthropic\b|\bgemini\b|\bllama\b|\bdeepseek\b|\bqwen\b|\bmistral\b|\bgrok\b|\bLLMs?\b|\bkimi\b", I),
 ("AI", "agents_automation", r"\bagents?\b|\bagentic|\bn8n\b|make\.com|zapier|activepieces|\bMCP\b|\bautomat|workflow|crew ?ai|langchain|langgraph|autogen|openclaw|\bmanus\b", I),
 ("AI", "ai_coding", r"claude code|\bcursor\b|windsurf|antigravity|\bcodex\b|copilot|vibe ?cod|\bbolt\.new\b|\blovable\b|replit|\bcline\b|roo ?code|\baider\b|\bkiro\b", I),
 ("AI", "genai_image", r"midjourney|stable diffusion|\bSDXL\b|\bflux\b|comfy ?ui|dall-?e|imagen|ideogram|leonardo|\blora\b|controlnet|nano ?banana|\bkrea\b|firefly", I),
 ("AI", "genai_video", r"\bsora\b|\bveo ?\d?\b|\bkling\b|\brunway\b|\bpika\b|hailuo|\bminimax\b|dream machine|\bwan ?2|hunyuan ?video|seedance|higgsfield|ai video|vid[eé]o ia|ai film|ai movie|ai animation|animation ia", I),
 ("AI", "genai_3d", r"text[- ]to[- ]3d|image[- ]to[- ]3d|\bmeshy\b|\btripo\b|hunyuan ?3d|\btrellis\b|ai 3d|3d ai|ia 3d|\bgenie ?\d|world models?|world labs|spatial intelligence", I),
 ("AI", "ai_general", r"\bAI\b|\bIA\b|artificial intelligence|intelligence artificielle|machine learning|deep learning|neural|\bAGI\b|\bASI\b|singularit", 0),
 ("AI", "local_open", r"\bollama\b|lm ?studio|local (llm|ai|model)|open[- ]source (ai|model|llm)|self[- ]host|hugging ?face|\bgguf\b|\bvllm\b", I),
 ("CITE", "solarpunk_city", r"solar ?punk|urbanism|urbanisme|city ?build|cities: skylines|ville du futur|future city|eco ?city|permacult|biomim|architecture|off[- ]grid|smart city", I),
 ("BIZ", "business_systems", r"\bsaas\b|startup|business|entrepreneur|\bnotion\b|clickup|airtable|supabase|second brain|productivit|e-?myth|solopreneur|one[- ]person|agency", I),
]
_RX = [(t, s, re.compile(p, f)) for t, s, p, f in TAXONOMY]
THEME_OF = {s: t for t, s, _ in _RX}

def classify(title):
    """Sorted sub-themes whose pattern matches the title."""
    return sorted({s for _, s, rx in _RX if rx.search(title or "")})

def themes(subs):
    return sorted({THEME_OF[s] for s in subs})

def h(obj):
    return hashlib.sha256(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def aid(p, s, n):
    return "asset:" + h([p, s, n])

def q(v):
    return "NULL" if v is None else "'" + str(v).replace("'", "''") + "'"

def ins(table, cols, rows):
    for i in range(0, len(rows), BATCH):
        yield f"INSERT INTO aspace_v6.{table}({cols}) VALUES\n" + ",\n".join(rows[i:i + BATCH]) + "\nON CONFLICT DO NOTHING;"

def main(path, source, observed_at):
    subs_of = {}
    for r in csv.DictReader(open(path, encoding="utf-8", newline="")):
        vid = (r.get("ID_Video") or "").strip()
        if vid and vid not in subs_of:
            subs_of[vid] = classify(r.get("Titre_Video"))
        elif vid:
            subs_of[vid] = sorted(set(subs_of[vid]) | set(classify(r.get("Titre_Video"))))
    ref = f"{TAXONOMY_VERSION}:{source}"
    theme_rows = [f"({q(aid('aspace', TAXONOMY_VERSION, s))},'aspace',{q(TAXONOMY_VERSION)},{q(s)},'native_id','theme')" for _, s, _ in _RX]
    video_rows, rel_rows = [], []
    sub_ct, theme_ct, combo_ct = Counter(), Counter(), Counter()
    for vid, subs in sorted(subs_of.items()):
        if not subs:
            continue
        v = aid("youtube", "video", vid)
        video_rows.append(f"({q(v)},'youtube','video',{q(vid)},'native_id','video')")
        for s in subs:
            t = aid("aspace", TAXONOMY_VERSION, s)
            rel_rows.append(f"({q('rel:' + h([v, t, 'about_theme']))},{q(v)},{q(t)},'about_theme','hypothesis',{q(ref)})")
            sub_ct[s] += 1
        for t in themes(subs):
            theme_ct[t] += 1
        combo_ct["+".join(t for t in themes(subs) if t in ("3D", "ANIM", "AI")) or "other"] += 1
    tagged = len(video_rows)
    lim = f"{TAXONOMY_VERSION}: {tagged} of {len(subs_of)} videos tagged by title keywords; relations are hypotheses, not verdicts"
    out = []
    out += ins("asset", "id,provider,scope,native_id,identity_quality,kind", theme_rows + video_rows)
    out += ins("asset_relation", "id,from_id,to_id,predicate,status,source_ref", rel_rows)
    out.append(f"INSERT INTO aspace_v6.coverage(id,scope,status,limitation,source_ref,observed_at) VALUES ({q('coverage:' + h([TAXONOMY_VERSION, source, observed_at]))},{q('youtube:' + TAXONOMY_VERSION)},'partial',{q(lim)},{q(ref)},{q(observed_at)}) ON CONFLICT DO NOTHING;")
    print("\n".join(out))
    report = {"taxonomy": TAXONOMY_VERSION, "videos": len(subs_of), "videos_tagged": tagged, "relations": len(rel_rows),
              "themes": dict(sorted(theme_ct.items())), "subthemes": dict(sub_ct.most_common()), "combos": dict(combo_ct.most_common())}
    sys.stderr.write(json.dumps(report, indent=1) + "\n")
    return report

if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
