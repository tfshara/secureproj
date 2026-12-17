import datetime
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path

from governance import audit

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "incidents.db"
QUARANTINE_DIR = ROOT / "quarantine"
# Default OFF = safe: asli files tab tak move nahi hongi jab tak INCIDENT_QUARANTINE=1 na ho.
QUARANTINE_ENABLED = os.getenv("INCIDENT_QUARANTINE", "0") == "1"

TRANSITIONS = {
    "OPEN": {"ACKNOWLEDGED", "RESOLVED"},
    "ACKNOWLEDGED": {"RESOLVED"},
    "RESOLVED": set(),
}

# Rule table: policy ID -> severity + response actions.
# Koi action cloud/production infra ko automatically nahi badalta (approval-based).
RESPONSES = {
    "SEC-001": {"severity": "CRITICAL",
                "actions": ["block_deployment", "quarantine_artifact"]},
    "SEC-002": {"severity": "HIGH",
                "actions": ["block_release", "recommend_package_upgrade"]},
    "SEC-003": {"severity": "CRITICAL",
                "actions": ["block_deployment", "generate_remediation_steps"]},
    "SEC-005": {"severity": "HIGH",
                "actions": ["create_access_review_request"]},
    "SEC-006": {"severity": "MEDIUM",
                "actions": ["require_provenance_registration"]},
    "SEC-007": {"severity": "MEDIUM",
                "actions": ["require_security_scan"]},
}
DEFAULT_RESPONSE = {"severity": "MEDIUM", "actions": ["manual_investigation"]}

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS incidents ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, rule_id TEXT NOT NULL, "
    "title TEXT NOT NULL, severity TEXT NOT NULL, status TEXT NOT NULL, "
    "observed TEXT, actions TEXT, recommendation TEXT, "
    "opened_utc TEXT NOT NULL, last_seen_utc TEXT NOT NULL, "
    "occurrences INTEGER NOT NULL, resolved_utc TEXT, note TEXT)"
)


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _con(db_path=None):
    con = sqlite3.connect(db_path or DB)
    con.row_factory = sqlite3.Row
    con.execute(SCHEMA)
    return con


def _clean(row):
    d = dict(row)
    d["actions"] = json.loads(d["actions"] or "[]")
    return d


def _quarantine(rel_path, rule_id, reason):
    src = (ROOT / rel_path)
    try:
        src.resolve().relative_to(ROOT.resolve())
    except ValueError:
        return "skipped (path outside project): " + rel_path
    if not src.exists():
        return "skipped (file not found): " + rel_path
    if not QUARANTINE_ENABLED:
        return "DRY RUN (would quarantine): " + rel_path
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = QUARANTINE_DIR / (stamp + "_" + src.name)
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    shutil.move(str(src), str(dest))
    meta = {"original_path": rel_path, "quarantined_utc": _now(),
            "sha256_at_quarantine": digest, "rule": rule_id, "reason": reason}
    Path(str(dest) + ".meta.json").write_text(json.dumps(meta, indent=2))
    return "quarantined: " + rel_path + " -> " + dest.name


def _recommendation(v, facts):
    text = v.get("remediation") or "Investigate manually."
    if v["id"] == "SEC-002":
        notes = []
        for p in (facts.get("vulnerable_packages") or [])[:5]:
            fixed = ", ".join((p.get("fix_versions") or [])[:3]) or "no fix listed"
            notes.append("%s %s (fixed in: %s)" % (p.get("package"), p.get("version"), fixed))
        if notes:
            text += " Packages: " + "; ".join(notes) + "."
    return text


def respond(policy_result, facts, actor="system", db_path=None, allow_quarantine=True):
    """policy_result = policy.engine.decide() ka output. Har violation = ek incident."""
    results = []
    con = _con(db_path)
    try:
        for v in policy_result.get("violations", []):
            rule = RESPONSES.get(v["id"], DEFAULT_RESPONSE)
            now = _now()
            existing = con.execute(
                "SELECT id FROM incidents WHERE rule_id=? AND status!='RESOLVED' "
                "ORDER BY id DESC LIMIT 1", (v["id"],)).fetchone()
            if existing:
                con.execute("UPDATE incidents SET occurrences=occurrences+1, "
                            "last_seen_utc=? WHERE id=?", (now, existing["id"]))
                con.commit()
                row = _clean(con.execute("SELECT * FROM incidents WHERE id=?",
                                         (existing["id"],)).fetchone())
                row["new"] = False
                results.append(row)
                continue

            actions = []
            for a in rule["actions"]:
                if a == "quarantine_artifact":
                    if not allow_quarantine:
                        actions.append("quarantine_artifact: recommended (disabled in this context)")
                        continue
                    failed = (facts.get("integrity_detail") or {}).get("failed_files") or []
                    bad = [f["file"] for f in failed if f.get("problem") == "hash mismatch"]
                    if not bad:
                        actions.append(a + ": nothing to quarantine")
                    for rel in bad:
                        actions.append(a + ": " + _quarantine(rel, v["id"], v["title"]))
                else:
                    actions.append(a)

            recommendation = _recommendation(v, facts)
            cur = con.execute(
                "INSERT INTO incidents (rule_id, title, severity, status, observed, "
                "actions, recommendation, opened_utc, last_seen_utc, occurrences) "
                "VALUES (?,?,?,?,?,?,?,?,?,1)",
                (v["id"], v["title"], rule["severity"], "OPEN",
                 str(v.get("observed")), json.dumps(actions), recommendation, now, now))
            con.commit()
            iid = cur.lastrowid
            audit.append_audit("incident_opened",
                               {"incident_id": iid, "rule": v["id"],
                                "severity": rule["severity"], "actions": actions},
                               actor=actor)
            row = _clean(con.execute("SELECT * FROM incidents WHERE id=?",
                                     (iid,)).fetchone())
            row["new"] = True
            results.append(row)
    finally:
        con.close()
    return results


def list_incidents(status=None):
    con = _con()
    try:
        if status:
            rows = con.execute("SELECT * FROM incidents WHERE status=? ORDER BY id",
                               (status.upper(),)).fetchall()
        else:
            rows = con.execute("SELECT * FROM incidents ORDER BY id").fetchall()
        return [_clean(r) for r in rows]
    finally:
        con.close()


def set_status(incident_id, new_status, actor, note=""):
    new_status = new_status.upper()
    con = _con()
    try:
        row = con.execute("SELECT status FROM incidents WHERE id=?",
                          (incident_id,)).fetchone()
        if row is None:
            raise KeyError("no such incident")
        if new_status not in TRANSITIONS.get(row["status"], set()):
            raise ValueError("cannot move %s -> %s" % (row["status"], new_status))
        resolved = _now() if new_status == "RESOLVED" else None
        con.execute("UPDATE incidents SET status=?, resolved_utc=COALESCE(?, resolved_utc), "
                    "note=? WHERE id=?", (new_status, resolved, note, incident_id))
        con.commit()
    finally:
        con.close()
    audit.append_audit("incident_" + new_status.lower(),
                       {"incident_id": incident_id, "note": note}, actor=actor)
    return new_status


def incident_summary():
    con = _con()
    try:
        by_status = {r["status"]: r["n"] for r in con.execute(
            "SELECT status, COUNT(*) AS n FROM incidents GROUP BY status")}
        open_by_sev = {r["severity"]: r["n"] for r in con.execute(
            "SELECT severity, COUNT(*) AS n FROM incidents "
            "WHERE status!='RESOLVED' GROUP BY severity")}
    finally:
        con.close()
    return {"by_status": by_status, "open_by_severity": open_by_sev}
