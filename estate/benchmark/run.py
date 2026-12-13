"""W07-M01: run the Sovereignty Benchmark on a local replay and publish a dated score (JSON).

No language model anywhere: each answer is the output of one SQL statement, compared exactly
with the expected answer. Usage: python3 estate/benchmark/run.py questions.json "<psql command>" > score.json
"""
import datetime, json, shlex, subprocess, sys

HELPER = """CREATE SCHEMA IF NOT EXISTS aspace_bench;
CREATE OR REPLACE FUNCTION aspace_bench.refused(stmt text) RETURNS text LANGUAGE plpgsql AS $f$
BEGIN
  BEGIN
    EXECUTE stmt;
    RAISE EXCEPTION USING ERRCODE='BENCH', MESSAGE='accepted';
  EXCEPTION
    WHEN SQLSTATE 'BENCH' THEN RETURN 'accepted';
    WHEN OTHERS THEN RETURN 'refused';
  END;
END $f$;"""

def run(psql, sql):
    p = subprocess.run(shlex.split(psql) + ["-XAtq", "-v", "ON_ERROR_STOP=1", "-c", sql], capture_output=True, text=True)
    return (p.stdout.strip() if p.returncode == 0 else "ERROR: " + p.stderr.strip().splitlines()[-1])

def main(path, psql):
    spec = json.load(open(path))
    run(psql, HELPER)
    results = []
    for q in spec["questions"]:
        # SET LOCAL needs a transaction; each question runs alone and is rolled back by the helper.
        got = run(psql, "BEGIN; " + q["sql"] + "; ROLLBACK;" if "SET LOCAL" in q["sql"] else q["sql"])
        got = got.splitlines()[-1] if got else got
        results.append({"id": q["id"], "question": q["q"], "expected": q["expected"], "got": got, "pass": got == q["expected"], "source": q["source"]})
    passed = sum(r["pass"] for r in results)
    score = {"benchmark": spec["name"], "run_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
             "total": len(results), "passed": passed, "score": round(passed / len(results), 4), "llm_judge": False, "results": results}
    json.dump(score, sys.stdout, ensure_ascii=False, indent=1); sys.stdout.write("\n")
    return 0 if passed == len(results) else 1

if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
