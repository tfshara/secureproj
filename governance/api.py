import datetime
import hmac
import json
import os
import re
import sqlite3
from pathlib import Path

from flask import Blueprint, Response, jsonify, request

from governance import approvals, audit
from incident import responder
from supply_chain.checks import run_supply_chain_checks

gov_bp = Blueprint("governance_ui", __name__)
ROOT = Path(__file__).resolve().parent.parent
SIM_DB = ROOT / "incidents_simulation.db"


def _read_incidents(db_path):
    """Incident table ko seedha padhta hai (live ya simulation DB)."""
    if not Path(db_path).exists():
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute("SELECT * FROM incidents ORDER BY id DESC LIMIT 100").fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["actions"] = json.loads(d.get("actions") or "[]")
            out.append(d)
        return out
    except sqlite3.Error:
        return []
    finally:
        con.close()


def _last_assessment():
    try:
        from supply_chain import deploy_guard
        with deploy_guard._lock:
            decision = deploy_guard._last["decision"]
            stamp = deploy_guard._last["time"]
        if stamp is None:
            return None
        age = (datetime.datetime.now(datetime.timezone.utc) - stamp).total_seconds()
        return {"decision": decision, "age_seconds": int(age)}
    except Exception:
        return None


def _auth_error():
    token = os.getenv("GOVERNANCE_TOKEN", "")
    if not token:
        return jsonify({"error": "write actions are disabled: set GOVERNANCE_TOKEN before starting the server"}), 403
    sent = request.headers.get("X-Governance-Token", "")
    if not hmac.compare_digest(token.encode("utf-8"), sent.encode("utf-8")):
        return jsonify({"error": "invalid token"}), 403
    return None


def _reviewer(data):
    return re.sub(r"[^A-Za-z0-9_.-]", "", str(data.get("reviewer", "")))[:40]


@gov_bp.route("/governance")
def governance_page():
    return Response(PAGE, mimetype="text/html")


@gov_bp.route("/api/governance/summary")
def governance_summary():
    facts = run_supply_chain_checks()
    supply = {
        "integrity_ok": facts["integrity_ok"],
        "provenance_found": facts["provenance_found"],
        "scan_available": facts["scan_available"],
        "vuln_count": facts["vuln_count"],
        "failed_files": facts["integrity_detail"].get("failed_files", []),
    }
    return jsonify({
        "supply_chain": supply,
        "last_assessment": _last_assessment(),
        "audit": audit.verify_chain(),
        "approvals": approvals.list_approvals(),
        "incidents_live": _read_incidents(responder.DB),
        "incidents_simulation": _read_incidents(SIM_DB),
        "write_enabled": bool(os.getenv("GOVERNANCE_TOKEN")),
    })


@gov_bp.route("/api/governance/approvals/<int:approval_id>/decide", methods=["POST"])
def governance_decide(approval_id):
    err = _auth_error()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    reviewer = _reviewer(data)
    if not reviewer:
        return jsonify({"error": "reviewer name required"}), 400
    try:
        status = approvals.decide(approval_id, reviewer, "reviewer",
                                  bool(data.get("approve")),
                                  str(data.get("comment", ""))[:200])
    except PermissionError as e:
        return jsonify({"error": str(e)}), 403
    except (KeyError, ValueError) as e:
        return jsonify({"error": str(e)}), 400
    return jsonify({"status": status})


@gov_bp.route("/api/governance/incidents/<int:incident_id>/status", methods=["POST"])
def governance_incident_status(incident_id):
    err = _auth_error()
    if err:
        return err
    data = request.get_json(silent=True) or {}
    reviewer = _reviewer(data)
    new_status = str(data.get("status", "")).upper()
    if not reviewer:
        return jsonify({"error": "reviewer name required"}), 400
    if new_status not in ("ACKNOWLEDGED", "RESOLVED"):
        return jsonify({"error": "status must be ACKNOWLEDGED or RESOLVED"}), 400
    try:
        note = str(data.get("note", ""))[:200]
        if new_status == "RESOLVED":
            from incident.extras import resolve_live_with_verification
            resolve_live_with_verification(incident_id, reviewer, note)
        else:
            responder.set_status(incident_id, new_status, reviewer, note)
    except KeyError as e:
        return jsonify({"error": str(e)}), 404
    except ValueError as e:
        return jsonify({"error": str(e)}), 409
    except Exception as e:
        return jsonify({"error": "Cannot verify/update incident: " + type(e).__name__}), 503
    return jsonify({"status": new_status})


@gov_bp.route("/governance/report/incidents")
def governance_report_incidents():
    from incident.extras import incident_report
    path = Path(incident_report())
    return Response(path.read_text(encoding="utf-8"), mimetype="text/plain",
                    headers={"Content-Disposition": 'attachment; filename="' + path.name + '"' })


@gov_bp.route("/governance/report/compliance")
def governance_report_compliance():
    try:
        from compliance.report import generate_compliance_report
        paths = generate_compliance_report(request.args.get("source") or None)
        return Response(Path(paths["html"]).read_text(encoding="utf-8"), mimetype="text/html")
    except Exception as e:
        return Response("Compliance report unavailable: " + type(e).__name__, status=501)


@gov_bp.route("/governance/report/evidence")
def governance_report_evidence():
    try:
        from compliance.report import generate_compliance_report
        paths = generate_compliance_report(request.args.get("source") or None)
        return Response(Path(paths["json"]).read_text(encoding="utf-8"),
                        mimetype="application/json")
    except Exception as e:
        return Response("Evidence report unavailable: " + type(e).__name__, status=501)

PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Governance Centre</title>
<style>
body{font-family:Arial,sans-serif;margin:0;background:#0f172a;color:#e2e8f0}
header{padding:14px 24px;background:#111c34;border-bottom:1px solid #1e293b;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
h1{font-size:18px;margin:0 14px 0 0}
input{background:#0b1220;color:#e2e8f0;border:1px solid #334155;border-radius:6px;padding:6px 8px;font-size:12px}
button{background:#1d4ed8;color:#fff;border:0;border-radius:6px;padding:5px 9px;font-size:12px;cursor:pointer;margin-right:4px}
button.no{background:#b91c1c}button.alt{background:#334155}
a{color:#93c5fd;font-size:12px}
main{padding:18px 24px;display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}
.card{background:#111c34;border:1px solid #1e293b;border-radius:10px;padding:14px;overflow-x:auto}
.wide{grid-column:1/-1}
.card h2{font-size:12px;margin:0 0 10px;color:#94a3b8;letter-spacing:.05em;text-transform:uppercase}
table{width:100%;border-collapse:collapse;font-size:12px}
th,td{text-align:left;padding:6px;border-bottom:1px solid #1e293b;vertical-align:top}
.b{display:inline-block;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:bold}
.b-ok{background:#14532d;color:#bbf7d0}.b-warn{background:#713f12;color:#fde68a}
.b-bad{background:#7f1d1d;color:#fecaca}.b-info{background:#1e3a8a;color:#bfdbfe}
.empty{color:#64748b;font-size:12px}
#msg{font-size:12px}
</style></head><body>
<header>
<h1>Governance Centre</h1>
<button onclick="load()">Refresh</button>
<input id="reviewer" placeholder="your name (reviewer)">
<input id="token" type="password" placeholder="governance token">
<a href="/governance/report/compliance?source=live" target="_blank">Live compliance</a>
<a href="/governance/report/compliance?source=simulation" target="_blank">Simulation compliance</a>
<a href="/governance/report/evidence?source=live" target="_blank">Live evidence JSON</a>
<a href="/governance/report/incidents">Live incident report</a>
<a href="/">Back to dashboard</a>
</header>
<main>
<div class="card"><h2>Supply chain</h2><div id="supply"></div></div>
<div class="card"><h2>Audit log</h2><div id="audit"></div></div>
<div class="card wide"><h2>Approvals</h2><div id="approvals"></div></div>
<div class="card wide"><h2>Incidents (live)</h2><div id="inc-live"></div></div>
<div class="card wide"><h2>Incidents from simulation (read-only)</h2><div id="inc-sim"></div></div>
<div class="card wide"><div id="msg"></div></div>
</main>
<script>
const $ = id => document.getElementById(id);
function esc(s){
  return String(s === null || s === undefined ? "" : s).replace(/[&<>"']/g, function(c){
    return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];
  });
}
function badge(text, cls){ return '<span class="b ' + cls + '">' + esc(text) + '</span>'; }
function sevCls(s){ return {CRITICAL:"b-bad", HIGH:"b-warn", MEDIUM:"b-info", LOW:"b-ok"}[s] || "b-info"; }
function stCls(s){ return {OPEN:"b-bad", ACKNOWLEDGED:"b-warn", RESOLVED:"b-ok", PENDING:"b-warn", APPROVED:"b-ok", REJECTED:"b-bad"}[s] || "b-info"; }
function incId(i){ return "INC-" + String(i.opened_utc).slice(0,4) + "-" + String(i.id).padStart(3, "0"); }
function row(label, value, cls){ return '<tr><td>' + esc(label) + '</td><td>' + badge(value, cls) + '</td></tr>'; }
function headers(){ return {"Content-Type":"application/json", "X-Governance-Token": $("token").value}; }
function msg(text, ok){ $("msg").innerHTML = badge(ok ? "OK" : "ERROR", ok ? "b-ok" : "b-bad") + " " + esc(text); }

async function api(path, opts){
  const r = await fetch(path, opts);
  const j = await r.json();
  if(!r.ok){ throw new Error(j.error || ("HTTP " + r.status)); }
  return j;
}

function renderSupply(s, last){
  let h = "<table>";
  h += row("Artifact integrity", s.integrity_ok ? "PASS" : "FAIL", s.integrity_ok ? "b-ok" : "b-bad");
  h += row("Provenance records", s.provenance_found ? "PASS" : "FAIL", s.provenance_found ? "b-ok" : "b-bad");
  let scan = !s.scan_available ? "UNAVAILABLE" : (s.vuln_count === 0 ? "0 vulnerabilities" : s.vuln_count + " vulnerabilities");
  h += row("Dependency scan", scan, (s.scan_available && s.vuln_count === 0) ? "b-ok" : "b-warn");
  if(last){ h += row("Last assessment", last.decision + " (" + last.age_seconds + "s ago)", last.decision === "DEPLOY" ? "b-ok" : "b-warn"); }
  h += "</table>";
  if(s.failed_files && s.failed_files.length){ h += "<p>" + esc(JSON.stringify(s.failed_files)) + "</p>"; }
  $("supply").innerHTML = h;
}

function renderAudit(a){
  let h = "<table>";
  h += row("Chain", a.chain_ok ? "VALID" : "BROKEN", a.chain_ok ? "b-ok" : "b-bad");
  h += row("Entries", String(a.entries), "b-info");
  h += row("Signed head", String(a.head), a.head === "valid" ? "b-ok" : "b-warn");
  h += "</table>";
  if(a.reason){ h += "<p>" + esc(a.reason) + "</p>"; }
  $("audit").innerHTML = h;
}

function renderApprovals(list){
  if(!list.length){ $("approvals").innerHTML = '<div class="empty">No approval requests yet.</div>'; return; }
  let h = "<table><tr><th>ID</th><th>Model</th><th>Risk</th><th>Summary</th><th>Requested by</th><th>Status</th><th>Reviewer</th><th></th></tr>";
  list.slice().reverse().forEach(function(a){
    let btn = "";
    if(a.status === "PENDING"){
      btn = '<button onclick="decide(' + a.id + ', true)">Approve</button><button class="no" onclick="decide(' + a.id + ', false)">Reject</button>';
    }
    h += "<tr><td>" + a.id + "</td><td>" + esc(a.model) + "</td><td>" + esc(a.risk_score) + "</td><td>" + esc(a.summary) +
         "</td><td>" + esc(a.requested_by) + "</td><td>" + badge(a.status, stCls(a.status)) + "</td><td>" + esc(a.reviewer) +
         "</td><td>" + btn + "</td></tr>";
  });
  $("approvals").innerHTML = h + "</table>";
}

function renderIncidents(list, target, live){
  if(!list.length){ $(target).innerHTML = '<div class="empty">No incidents.</div>'; return; }
  let h = "<table><tr><th>ID</th><th>Severity</th><th>Status</th><th>Rule</th><th>Title</th><th>Seen</th><th>Actions taken</th><th></th></tr>";
  list.forEach(function(i){
    let btn = "";
    if(live && i.status === "OPEN"){ btn += '<button class="alt" onclick="setStatus(' + i.id + ', \'ACKNOWLEDGED\')">Acknowledge</button>'; }
    if(live && i.status !== "RESOLVED"){ btn += '<button onclick="setStatus(' + i.id + ', \'RESOLVED\')">Resolve</button>'; }
    h += "<tr><td>" + esc(incId(i)) + "</td><td>" + badge(i.severity, sevCls(i.severity)) + "</td><td>" + badge(i.status, stCls(i.status)) +
         "</td><td>" + esc(i.rule_id) + "</td><td>" + esc(i.title) + "</td><td>" + esc(i.occurrences) + "</td><td>" +
         esc((i.actions || []).join("; ")) + "</td><td>" + btn + "</td></tr>";
  });
  $(target).innerHTML = h + "</table>";
}

async function load(){
  try{
    const d = await api("/api/governance/summary");
    renderSupply(d.supply_chain, d.last_assessment);
    renderAudit(d.audit);
    renderApprovals(d.approvals);
    renderIncidents(d.incidents_live, "inc-live", true);
    renderIncidents(d.incidents_simulation, "inc-sim", false);
    if(!d.write_enabled){ msg("Read-only: the server was started without GOVERNANCE_TOKEN, so approve/resolve are disabled.", false); }
  }catch(e){ msg(e.message, false); }
}

async function decide(id, approve){
  const comment = prompt("Comment (optional)") || "";
  try{
    await api("/api/governance/approvals/" + id + "/decide", {method:"POST", headers: headers(),
      body: JSON.stringify({approve: approve, reviewer: $("reviewer").value.trim(), comment: comment})});
    msg("Approval #" + id + (approve ? " approved" : " rejected"), true);
  }catch(e){ msg(e.message, false); }
  load();
}

async function setStatus(id, status){
  const note = prompt(status === "RESOLVED" ? "Remediation note (the server will recheck the rule)" : "Note (optional)") || "";
  try{
    await api("/api/governance/incidents/" + id + "/status", {method:"POST", headers: headers(),
      body: JSON.stringify({status: status, reviewer: $("reviewer").value.trim(), note: note})});
    msg("Incident " + id + " set to " + status, true);
  }catch(e){ msg(e.message, false); }
  load();
}

load();
</script></body></html>
"""
