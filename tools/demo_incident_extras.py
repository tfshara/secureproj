import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.pop("SLACK_WEBHOOK_URL", None)

from governance import approvals, audit
from incident import extras, responder

DEMO = ROOT / "security_reports" / "demo_incident_extras"
DEMO.mkdir(parents=True, exist_ok=True)
audit.AUDIT_FILE = DEMO / "audit.jsonl"
audit.HEAD_FILE = DEMO / "head.json"
approvals.DB = DEMO / "gov.db"
responder.DB = DEMO / "incidents.db"
extras.REPORT_DIR = DEMO
extras.NOTIFY_LOG = DEMO / "notifications.log"
for p in (audit.AUDIT_FILE, audit.HEAD_FILE, approvals.DB,
          responder.DB, extras.NOTIFY_LOG):
    if p.exists():
        p.unlink()

signals = {"error_rate": 0.12, "latency_spike": 0.88, "accuracy_drift": 0.12,
           "model_access_count": 145, "throttle_count": 8}

print("1. Runtime incidents from real signals")
created = extras.respond_runtime(signals, risk_score=0.95)
for c in created:
    print("  %s %-6s %-22s %s %s" % (extras.display_id(c), c["severity"],
          c["title"], c["status"], "new" if c["new"] else "dup"))
print("  new:", sum(1 for c in created if c["new"]))

print("\n2. Same signals again (dedup)")
again = extras.respond_runtime(signals, risk_score=0.95)
print("  new:", sum(1 for c in again if c["new"]))

print("\n3. Approval requests (rollback is recommended, never automatic)")
for a in approvals.list_approvals("PENDING"):
    print("  #%s %s" % (a["id"], a["summary"]))

print("\n4. Notifications log")
print(extras.NOTIFY_LOG.read_text().strip())

print("\n5. Verified resolution")
for label, facts in (("no fresh evidence", None),
                     ("error_rate still 0.12", {"error_rate": 0.12}),
                     ("error_rate fixed to 0.02", {"error_rate": 0.02})):
    try:
        r = extras.resolve_with_verification(1, "reviewer1", "checked", facts)
        print("  %-26s -> %s" % (label, r))
    except ValueError as e:
        print("  %-26s -> REFUSED: %s" % (label, e))

print("\n6. Report:", extras.incident_report())
r = audit.verify_chain()
print("7. Audit chain: chain_ok=%s entries=%s head=%s" % (r["chain_ok"], r["entries"], r["head"]))
