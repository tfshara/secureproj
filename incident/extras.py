import datetime
import os
from pathlib import Path

from governance import approvals
from incident import responder
from policy.engine import evaluate, load_policies
from supply_chain.checks import run_supply_chain_checks

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "security_reports"
NOTIFY_LOG = REPORT_DIR / "notifications.log"

# Runtime playbooks. Rollback sirf RECOMMEND hota hai (approval ke saath), automatic nahi.
responder.RESPONSES.update({
    "RT-001": {"severity": "HIGH",
               "actions": ["recommend_rollback_review", "investigate_infrastructure"]},
    "RT-002": {"severity": "HIGH",
               "actions": ["recommend_rollback_review", "investigate_model_degradation"]},
    "RT-003": {"severity": "HIGH",
               "actions": ["generate_security_alert", "review_access_logs"]},
    "RT-004": {"severity": "HIGH",
               "actions": ["recommend_rollback_review", "investigate_infrastructure"]},
    "RT-005": {"severity": "HIGH",
               "actions": ["investigate_throttling", "recommend_capacity_review"]},
})

# (id, title, signal, limit, remediation). Limits wahi hain jo app.py ke run_risk() mein hain.
RUNTIME_RULES = [
    ("RT-001", "High Lambda error rate", "error_rate", 0.10,
     "Investigate infrastructure and recent changes; roll back the canary if the error rate persists."),
    ("RT-002", "Model accuracy drift", "accuracy_drift", 0.15,
     "Investigate model degradation and data changes; roll back if accuracy keeps falling."),
    ("RT-003", "High pipeline execution frequency (24h)", "model_access_count", 200,
     "Review unexpected pipeline runs and their initiators. This is an activity proxy, not model inference access."),
    ("RT-004", "High normalized Lambda latency", "latency_spike", 0.50,
     "Investigate infrastructure load; review rollback if latency stays high."),
    ("RT-005", "High Lambda throttling", "throttle_count", 5,
     "Review Lambda concurrency limits, invocation patterns and capacity."),
]


def display_id(inc):
    return "INC-%s-%03d" % (str(inc["opened_utc"])[:4], inc["id"])


def notify(inc):
    """Hamesha local log mein likhta hai; SLACK_WEBHOOK_URL set ho tabhi Slack par bhejta hai."""
    REPORT_DIR.mkdir(exist_ok=True)
    msg = "%s %s | %s | %s | %s" % (display_id(inc), inc["severity"],
                                    inc["rule_id"], inc["title"], inc["status"])
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(NOTIFY_LOG, "a", encoding="utf-8") as f:
        f.write(stamp + " " + msg + "\n")
    url = os.getenv("SLACK_WEBHOOK_URL")
    if not url:
        return "logged (no webhook configured)"
    try:
        import requests
        r = requests.post(url, json={"text": msg}, timeout=5)
        return "slack: HTTP %s" % r.status_code
    except Exception as e:
        return "slack failed: " + type(e).__name__


def respond_and_notify(policy_result, facts, actor="system"):
    created = responder.respond(policy_result, facts, actor=actor)
    for inc in created:
        if inc["new"]:
            notify(inc)
    return created


def runtime_violations(signals):
    out = []
    for rid, title, field, limit, fix in RUNTIME_RULES:
        try:
            value = float(signals.get(field))
        except (TypeError, ValueError):
            continue
        if value > limit:
            out.append({"id": rid, "title": title, "action": "MANUAL REVIEW",
                        "observed": value, "remediation": fix})
    return out


def respond_runtime(signals, risk_score=0.0, model="secure-ml-deploy", actor="system"):
    violations = runtime_violations(signals)
    if not violations:
        return []
    created = responder.respond({"violations": violations}, {}, actor=actor)
    for inc in created:
        if not inc["new"]:
            continue
        if any("rollback" in a for a in inc["actions"]):
            approvals.request_review(
                model, risk_score,
                "Rollback review: %s (observed %s)" % (inc["title"], inc["observed"]),
                requested_by="incident-engine")
        notify(inc)
    return created


def _still_violated(rule_id, facts):
    """(checked, violated). checked=False ka matlab: taaza evidence nahi hai."""
    for rid, title, field, limit, fix in RUNTIME_RULES:
        if rid == rule_id:
            value = facts.get(field)
            if value is None:
                return False, None
            return True, float(value) > limit
    for p in load_policies():
        if p["id"] == rule_id:
            if facts.get(p["field"]) is None:
                return False, None
            return True, bool(evaluate(facts, "prod", policies=[p])["violations"])
    return False, None


def resolve_with_verification(incident_id, actor, note="", extra_facts=None):
    """Incident tabhi RESOLVED hota hai jab problem sach mein theek ho chuki ho."""
    inc = next((i for i in responder.list_incidents() if i["id"] == incident_id), None)
    if inc is None:
        raise KeyError("no such incident")
    facts = run_supply_chain_checks()
    facts.update(extra_facts or {})
    checked, violated = _still_violated(inc["rule_id"], facts)
    if not checked:
        raise ValueError("cannot verify %s: no fresh evidence (pass extra_facts)"
                         % inc["rule_id"])
    if violated:
        raise ValueError("%s is still violated; fix it before resolving" % inc["rule_id"])
    return responder.set_status(incident_id, "RESOLVED", actor,
                                (note + " [verified]").strip())


def incident_report():
    rows = responder.list_incidents()
    REPORT_DIR.mkdir(exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc)
    lines = ["# Incident Report", "", "Generated (UTC): " + now.isoformat(), "",
             "| ID | Severity | Status | Rule | Title | Seen | Opened | Resolved |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
            display_id(r), r["severity"], r["status"], r["rule_id"], r["title"],
            r["occurrences"], r["opened_utc"][:19], (r["resolved_utc"] or "-")[:19]))
    lines.append("")
    lines.append("## Details")
    for r in rows:
        lines += ["", "### %s %s" % (display_id(r), r["title"]),
                  "- Actions: " + "; ".join(r["actions"]),
                  "- Recommendation: " + (r["recommendation"] or "-"),
                  "- Note: " + (r["note"] or "-")]
    path = REPORT_DIR / ("incident_report_" + now.strftime("%Y%m%d_%H%M%S") + ".md")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)



def record_assessment_incidents(policy_violations, facts, simulation=False):
    """Single incident path used by assessments and observed runtime monitoring.

    Simulations use a separate database and never send live notifications.
    Runtime playbooks recommend actions; do not execute AWS rollback here.
    """
    db_path = ROOT / "incidents_simulation.db" if simulation else responder.DB
    violations = list(policy_violations) + runtime_violations(facts)
    if not violations:
        return []
    created = responder.respond(
        {"violations": violations}, facts, actor="simulation" if simulation else "live",
        db_path=db_path, allow_quarantine=False)
    if not simulation:
        for inc in created:
            if inc["new"]:
                # Only real observed incidents can send a configured notification.
                try:
                    inc["notification"] = notify(inc)
                except Exception as exc:
                    inc["notification"] = "notification failed: " + type(exc).__name__
    return created


def resolve_live_with_verification(incident_id, actor, note=""):
    """Recheck the server-side evidence for the relevant control before closure.
    Never trust client-supplied signal values. Missing evidence cannot clear a rule.
    """
    inc = next((i for i in responder.list_incidents() if i["id"] == incident_id), None)
    if inc is None:
        raise KeyError("no such live incident")
    rid = inc["rule_id"]
    field = next((r[2] for r in RUNTIME_RULES if r[0] == rid), None)
    if field is None:
        field = next((p["field"] for p in load_policies() if p["id"] == rid), None)
    if not field:
        raise ValueError("Unknown incident control; cannot verify resolution")
    if field in {"dataset_public", "permission_change", "latency_spike",
                 "error_rate", "throttle_count", "model_access_count"}:
        from aws_signals import fetch_all_signals
        facts = fetch_all_signals()
    elif field == "accuracy_drift":
        from monitoring.ml_behaviour import load_measured_metrics
        facts = load_measured_metrics()
    else:
        facts = run_supply_chain_checks()
    checked, violated = _still_violated(rid, facts)
    if not checked:
        raise ValueError("Cannot resolve: required evidence is unavailable")
    if violated:
        raise ValueError("Cannot resolve: " + rid + " is still triggered")
    if field == "permission_change" and not note.strip():
        raise ValueError("Provide a note documenting review of the earlier IAM changes")
    # This verifies the observed rule, not proof of complete root-cause remediation.
    return responder.set_status(incident_id, "RESOLVED", actor,
                                (note + " [rule rechecked against server evidence]").strip())
