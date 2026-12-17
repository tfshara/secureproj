import datetime
import json
from pathlib import Path

from governance import approvals, audit
from policy.engine import decide
from supply_chain.checks import run_supply_chain_checks

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "security_reports"

LIMITS = [
    "This report covers selected technical checks of this project only. "
    "It does not certify compliance with any standard.",
    "Signature verification proves integrity and provenance of artifacts, "
    "not that the original model is benign.",
    "Cloud signals (S3 exposure, IAM changes) are not part of this standalone report.",
]


def _markdown(r):
    d = r["decision"]
    ac = r["audit_chain"]
    lines = [
        "# Deployment Security Evidence", "",
        "Generated (UTC): " + r["generated_utc"],
        "Environment: " + r["environment"], "",
        "## Decision",
        "- Final: **" + d["decision"] + "** (decided by: " + d["decided_by"] + ")",
        "- ML decision: " + d["ml_decision"] + " | Policy action: " + d["policy_action"],
        "- " + d["summary"], "",
        "## Policy violations",
    ]
    if r["policy_violations"]:
        for v in r["policy_violations"]:
            lines.append("- %s %s -> %s (observed: %s). Fix: %s" %
                         (v["id"], v["title"], v["action"], v["observed"], v["remediation"]))
    else:
        lines.append("- None")
    lines += ["", "## Supply chain checks"]
    lines += ["- %s: %s" % (k, v) for k, v in r["supply_chain"].items()]
    lines += ["", "## Audit log",
              "- chain ok: %s | entries: %s | signed head: %s" %
              (ac["chain_ok"], ac["entries"], ac["head"]), "",
              "## Approvals",
              "- pending: %s | total: %s" %
              (r["approvals"]["pending"], r["approvals"]["total"]), "",
              "## Scope and limits"]
    lines += ["- " + s for s in LIMITS]
    return "\n".join(lines) + "\n"


def generate_evidence(ml_decision="DEPLOY", env=None):
    facts = run_supply_chain_checks()
    res = decide(ml_decision, facts, env)
    report = {
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "environment": res["env"],
        "decision": {k: res[k] for k in ("decision", "ml_decision",
                                         "policy_action", "decided_by", "summary")},
        "policy_violations": res["violations"],
        "supply_chain": {k: facts[k] for k in ("integrity_ok", "provenance_found",
                                               "scan_available", "vuln_count")},
        "audit_chain": audit.verify_chain(),
        "approvals": {"pending": len(approvals.list_approvals("PENDING")),
                      "total": len(approvals.list_approvals())},
        "limits": LIMITS,
    }
    OUT.mkdir(exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    jpath = OUT / ("evidence_" + stamp + ".json")
    mpath = OUT / ("evidence_" + stamp + ".md")
    jpath.write_text(json.dumps(report, indent=2, default=str))
    mpath.write_text(_markdown(report))
    return {"json": str(jpath), "markdown": str(mpath)}
