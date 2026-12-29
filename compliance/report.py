"""Selected project-policy compliance readiness report, not certification."""
import datetime
import html
import json
from pathlib import Path
from governance import audit, approvals
from policy.engine import load_policies

ROOT = Path(__file__).resolve().parent.parent

def generate_compliance_report(assessment_source=None):
    if assessment_source not in (None, "live", "simulation"):
        raise ValueError("Invalid assessment source")
    latest = None
    with audit._lock:
        chain = audit.verify_chain()
        if chain["chain_ok"] and audit.AUDIT_FILE.exists():
            for line in audit.AUDIT_FILE.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                event = json.loads(line)
                data = event.get("data", {})
                if (event.get("event") == "risk_assessment"
                        and "policy_violations" in data.get("result", {})
                        and (assessment_source is None or data.get("source") == assessment_source)):
                    latest = event
    generated = datetime.datetime.now(datetime.timezone.utc)
    controls = []
    result = latest["data"]["result"] if latest else {}
    source = latest["data"].get("source", "unknown") if latest else (assessment_source or "unknown")
    facts = {**(latest["data"].get("signals", {}) if latest else {}), **result.get("supply_chain", {})}
    violations = {v["id"]: v for v in result.get("policy_violations", [])}
    for policy in load_policies():
        rid = policy["id"]
        violation = violations.get(rid)
        if violation:
            status = "FAIL" if violation["action"] == "BLOCK" else "REVIEW"
        elif facts.get(policy["field"]) is None or not latest:
            status = "NOT ASSESSED"
        else:
            status = "PASS"
        controls.append({"control":rid,"title":policy["title"],"status":status,
                         "observed":violation.get("observed") if violation else facts.get(policy["field"]),
                         "remediation":policy.get("remediation") if violation else ""})
    evidence = {"generated_utc":generated.isoformat(), "assessment_source":source,
                "assessment_timestamp":latest["timestamp_utc"] if latest else None,
                "assessment_audit_seq":latest["seq"] if latest else None,
                "decision":result.get("decision","NOT ASSESSED"),
                "assessment_status":result.get("assessment_status","COMPLETE" if latest else "NOT ASSESSED"),
                "risk_score":result.get("risk_score"),
                "controls":controls,"audit_verification":chain,
                "assessment": latest["data"] if latest else None,
                "approvals":[a for a in approvals.list_approvals()
                             if (source == "live" and (a.get("summary") or "").startswith("[LIVE]"))
                             or (source == "simulation" and
                                 (a.get("requested_by") == "simulation" or
                                  (a.get("summary") or "").startswith("[SIMULATION]")))],
                "scope":"Selected SecureMLOps project controls; simulation is not production evidence. Not certification."}
    e = lambda x: html.escape(str(x if x is not None else "N/A"))
    rows = "".join("<tr>"+"".join("<td>"+e(v)+"</td>" for v in (c["control"],c["title"],c["status"],c["observed"],c["remediation"]))+"</tr>" for c in controls)
    warning = ("No usable assessment snapshot. Run an assessment first." if latest is None else
               "SIMULATION — illustrative evidence only." if source=="simulation" else "Recorded live assessment snapshot.")
    if result.get("assessment_status") == "INCOMPLETE":
        warning += " Incomplete evidence: full ML risk scoring was not performed."
    if not chain["chain_ok"] or chain["head"] != "valid":
        warning += " Audit evidence is not fully signature-verified."
    approvals_rows = "".join("<tr>"+"".join("<td>"+e(a.get(k))+"</td>" for k in ("id","summary","status","reviewer"))+"</tr>" for a in evidence["approvals"])
    page = """<!doctype html><html><head><meta charset="utf-8"><title>SecureMLOps compliance readiness</title>
    <style>body{font:15px Arial;margin:30px;color:#172039;background:#f8fafc}h1,h2{color:#122342}table{border-collapse:collapse;width:100%;background:white}th,td{padding:12px;text-align:left;border-bottom:1px solid #ddd;vertical-align:top}th{background:#e2e8f0}button{padding:10px} @media print{button,a{display:none}}</style></head><body>
    <a href="/governance">Back to Governance Centre</a><button onclick="window.print()">Print / Save PDF</button><h1>SecureMLOps Compliance Readiness Report</h1>"""
    page += "<p>"+e(warning)+"</p><p>Assessment timestamp: "+e(evidence["assessment_timestamp"])+" | Decision: <strong>"+e(evidence["decision"])+"</strong></p>"
    page += "<p>Assessment source: "+e(source)+" | Evidence status: "+e(evidence["assessment_status"])+" | Risk score: "+e(evidence["risk_score"])+"</p>"
    page += "<p>Audit chain valid: "+e(chain["chain_ok"])+" | Signed head: "+e(chain["head"])+"</p>"
    page += "<h2>Project security controls</h2><table><tr><th>ID</th><th>Control</th><th>Status</th><th>Observed</th><th>Remediation</th></tr>"+rows+"</table>"
    page += "<h2>Approval records (current)</h2><table><tr><th>ID</th><th>Summary</th><th>Status</th><th>Reviewer</th></tr>"+approvals_rows+"</table>"
    page += "<h2>Scope</h2><p>"+e(evidence["scope"])+"</p></body></html>"
    out = ROOT / "security_reports"
    out.mkdir(exist_ok=True)
    stamp = generated.strftime("%Y%m%d_%H%M%S_%f")
    jp, hp = out/("compliance_"+stamp+".json"), out/("compliance_"+stamp+".html")
    jp.write_text(json.dumps(evidence,indent=2,default=str),encoding="utf-8")
    hp.write_text(page,encoding="utf-8")
    return {"html":str(hp),"json":str(jp)}
