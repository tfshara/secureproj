import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from governance import approvals, audit

DEMO = ROOT / "security_reports" / "demo"
DEMO.mkdir(parents=True, exist_ok=True)


def fresh():
    audit.AUDIT_FILE = DEMO / "audit.jsonl"
    audit.HEAD_FILE = DEMO / "head.json"
    approvals.DB = DEMO / "gov.db"
    for p in (audit.AUDIT_FILE, audit.HEAD_FILE, approvals.DB):
        if p.exists():
            p.unlink()


def build_chain():
    audit.append_audit("deployment_decision",
                       {"model": "risk_model.pkl", "risk": 0.26, "decision": "DEPLOY"})
    audit.append_audit("deployment_decision",
                       {"model": "risk_model.pkl", "risk": 0.91, "decision": "BLOCK"})
    audit.append_audit("deployment_decision",
                       {"model": "risk_model.pkl", "risk": 0.44, "decision": "MANUAL REVIEW"})


def show(label, r):
    print("%-34s chain_ok=%s entries=%s broken_at=%s head=%s" %
          (label, r["chain_ok"], r["entries"], r["first_broken_seq"], r["head"]))


print("=== AUDIT LOG ===")
fresh()
build_chain()
show("1. Untouched log", audit.verify_chain())

lines = audit.AUDIT_FILE.read_text().splitlines()
lines[1] = lines[1].replace('"BLOCK"', '"DEPLOY"', 1)
audit.AUDIT_FILE.write_text("\n".join(lines) + "\n")
show("2. Entry 2 edited (BLOCK->DEPLOY)", audit.verify_chain())

fresh()
build_chain()
lines = audit.AUDIT_FILE.read_text().splitlines()
audit.AUDIT_FILE.write_text("\n".join(lines[:-1]) + "\n")
show("3. Last entry deleted", audit.verify_chain())

print("\n=== APPROVALS ===")
fresh()
rid = approvals.request_review("risk_model.pkl", 0.44,
                               "SEC-006 Model provenance unavailable",
                               requested_by="pipeline")
print("Review requested, id =", rid)
for who, role in (("dev1", "developer"), ("pipeline", "reviewer")):
    try:
        approvals.decide(rid, who, role, True)
    except PermissionError as e:
        print("BLOCKED (%s as %s): %s" % (who, role, e))
print("reviewer1 as reviewer ->", approvals.decide(rid, "reviewer1", "reviewer", True,
                                                  "origin verified"))
try:
    approvals.decide(rid, "reviewer1", "reviewer", False)
except ValueError as e:
    print("BLOCKED (second decision):", e)
show("4. Log after approval workflow", audit.verify_chain())
