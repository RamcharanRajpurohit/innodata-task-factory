"""Print a run's report as a table: python3 scripts/summary.py runs/<time>/report.json"""
import json
import sys

r = json.load(open(sys.argv[1]))
print(f"base {r['base_ref']} {r['base_commit']}")
print(f"{'task':30} {'tests':>5} {'lines':>5} {'mutants':>8} {'nop':>5} {'oracle':>6}")
for t in r["tasks"]:
    h = t.get("harbor", {})
    print(f"{t['slug']:30} {t['feature_tests']:5} {t['changed_lines']:5} {t['mutants']['killed']:>4}/{t['mutants']['tried']:<3} {h.get('nop', '-')!s:>5} {h.get('oracle', '-')!s:>6}")
print("rejected:", ", ".join(x["slug"] for x in r["rejected"]) or "none")
calls = r.get("model_calls", [])
print(f"model calls: {len(calls)}, tokens in {sum(c['tokens_in'] for c in calls):,}, out {sum(c['tokens_out'] for c in calls):,}")
