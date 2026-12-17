import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from governance import audit
from incident import responder
from policy.engine import decide

DEMO = ROOT / "security_reports" / "demo_incident"
DEMO.mkdir(parents=True, exist_ok=True)

audit.AUDIT_FILE = DEMO / "audit.jsonl"
audit.HEAD_FILE = DEMO / "head.json"
responder.DB = DEMO / "incidents.db"
responder.QUARANTINE_DIR = DEMO / "quarantine"
responder.QUARANTINE_ENABLED = True
for p in (audit.AUDIT_FILE, audit.HEAD_FILE, responder.DB):
    if p.exists():
        p.unlink()
if responder.QUARANTINE_DIR.exists():
    shutil.rmtree(responder.QUARANTINE_DIR)

fake = DEMO / "fake_model.pkl"
fake.write_bytes(b"pretend this is a tampered model")
rel = "security_reports/demo_incident/fake_model.pkl"

facts = {
    "integrity_ok": False,
    "integrity_detail": {"failed_files": [{"file": rel, "problem": "hash mismatch"}]},
    "provenance_found": False,
    "scan_available": True,
    "vuln_count": 3,
    "vulnerable_packages": [{"package": "flask", "version": "0.5",
                             "vuln_ids": ["PYSEC-2019-179"], "fix_versions": ["1.0"]}],
    "dataset_public": 0,
    "permission_change": 1,
}


def show(rows):
    print("%-4s %-8s %-9s %-13s %-5s %s" %
          ("id", "rule", "severity", "status", "seen", "title"))
    for r in rows:
        print("%-4s %-8s %-9s %-13s %-5s %s" %
              (r["id"], r["rule_id"], r["severity"], r["status"],
               r["occurrences"], r["title"]))


res = decide("DEPLOY", facts, "prod")
print("Policy decision (prod):", res["decision"], "| decided by:", res["decided_by"])
print("Rules fired:", ", ".join(v["id"] for v in res["violations"]))

print("\n1. First response")
created = responder.respond(res, facts)
print("new incidents opened:", sum(1 for c in created if c["new"]))
show(responder.list_incidents())
sec1 = next(c for c in created if c["rule_id"] == "SEC-001")
print("\nActions for SEC-001:")
for a in sec1["actions"]:
    print("  -", a)
print("tampered file still in place:", fake.exists())
print("quarantine folder:", sorted(p.name for p in (DEMO / "quarantine").iterdir()))
sec2 = next(c for c in created if c["rule_id"] == "SEC-002")
print("\nSEC-002 recommendation:", sec2["recommendation"])

print("\n2. Same problem again (deduplication)")
again = responder.respond(res, facts)
print("new incidents opened:", sum(1 for c in again if c["new"]))
show(responder.list_incidents())

print("\n3. Incident lifecycle")
iid = sec1["id"]
print("acknowledge ->", responder.set_status(iid, "ACKNOWLEDGED", "reviewer1", "looking into it"))
print("resolve     ->", responder.set_status(iid, "RESOLVED", "reviewer1", "artifact restored and re-signed"))
try:
    responder.set_status(iid, "ACKNOWLEDGED", "reviewer1")
except ValueError as e:
    print("BLOCKED:", e)
print("summary:", json.dumps(responder.incident_summary()))

print("\n4. Audit chain")
r = audit.verify_chain()
print("chain_ok=%s entries=%s head=%s" % (r["chain_ok"], r["entries"], r["head"]))
