import datetime
import sqlite3
from pathlib import Path

from governance import audit

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "governance.db"
REVIEW_ROLES = {"reviewer", "admin"}

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS approvals ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT NOT NULL, "
    "risk_score REAL, summary TEXT, requested_by TEXT NOT NULL, "
    "requested_utc TEXT NOT NULL, status TEXT NOT NULL, "
    "reviewer TEXT, reviewed_utc TEXT, comment TEXT)"
)


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _con():
    con = sqlite3.connect(DB)
    con.execute(SCHEMA)
    return con


def request_review(model, risk_score, summary, requested_by="system"):
    con = _con()
    try:
        cur = con.execute(
            "INSERT INTO approvals (model, risk_score, summary, requested_by, "
            "requested_utc, status) VALUES (?,?,?,?,?,'PENDING')",
            (model, float(risk_score), summary, requested_by, _now()))
        con.commit()
        rid = cur.lastrowid
    finally:
        con.close()
    audit.append_audit("review_requested",
                       {"approval_id": rid, "model": model,
                        "risk_score": float(risk_score), "summary": summary},
                       actor=requested_by)
    return rid


def list_approvals(status=None):
    con = _con()
    con.row_factory = sqlite3.Row
    try:
        if status:
            rows = con.execute("SELECT * FROM approvals WHERE status=? ORDER BY id",
                               (status,)).fetchall()
        else:
            rows = con.execute("SELECT * FROM approvals ORDER BY id").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def decide(approval_id, reviewer, role, approve, comment=""):
    if role not in REVIEW_ROLES:
        audit.append_audit("approval_denied_role",
                           {"approval_id": approval_id, "role": role},
                           actor=reviewer)
        raise PermissionError("role '" + role + "' cannot approve deployments")
    con = _con()
    try:
        row = con.execute("SELECT status, requested_by FROM approvals WHERE id=?",
                          (approval_id,)).fetchone()
        if row is None:
            raise KeyError("no such approval")
        if row[0] != "PENDING":
            raise ValueError("already " + row[0])
        if reviewer == row[1]:
            raise PermissionError("requester cannot approve their own request")
        status = "APPROVED" if approve else "REJECTED"
        con.execute("UPDATE approvals SET status=?, reviewer=?, reviewed_utc=?, "
                    "comment=? WHERE id=?",
                    (status, reviewer, _now(), comment, approval_id))
        con.commit()
    finally:
        con.close()
    audit.append_audit("review_" + status.lower(),
                       {"approval_id": approval_id, "comment": comment},
                       actor=reviewer)
    return status
