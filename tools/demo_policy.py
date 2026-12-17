import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from policy.engine import decide
from supply_chain.checks import run_supply_chain_checks

GOOD = {"integrity_ok": True, "provenance_found": True, "scan_available": True,
        "vuln_count": 0, "dataset_public": 0, "permission_change": 0}

CASES = [
    ("All checks pass", {}, "DEPLOY", "prod"),
    ("Model file tampered", {"integrity_ok": False}, "DEPLOY", "prod"),
    ("Dataset public", {"dataset_public": 1}, "DEPLOY", "prod"),
    ("Provenance missing", {"provenance_found": False}, "DEPLOY", "dev"),
    ("Provenance missing", {"provenance_found": False}, "DEPLOY", "prod"),
    ("Dependency vulns found", {"vuln_count": 3}, "DEPLOY", "staging"),
    ("Dependency vulns found", {"vuln_count": 3}, "DEPLOY", "prod"),
    ("Scan report missing", {"scan_available": False, "vuln_count": None}, "DEPLOY", "staging"),
    ("Policies clean, ML says BLOCK", {}, "BLOCK", "prod"),
]

print("%-32s %-8s %-14s %-14s %-10s %s" %
      ("Scenario", "env", "ML says", "FINAL", "by", "rules"))
for name, change, ml, env in CASES:
    facts = dict(GOOD)
    facts.update(change)
    r = decide(ml, facts, env)
    ids = ",".join(v["id"] for v in r["violations"]) or "-"
    print("%-32s %-8s %-14s %-14s %-10s %s" %
          (name, env, ml, r["decision"], r["decided_by"], ids))

real = decide("DEPLOY", run_supply_chain_checks(), "prod")
print("\nReal facts today (prod):", real["decision"], "-", real["summary"])
