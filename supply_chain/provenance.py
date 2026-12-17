import datetime
import json
import sqlite3
from pathlib import Path

from supply_chain.integrity_checker import verify_manifest

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent
DB = ROOT / "provenance.db"
MANIFEST = BASE / "manifest.json"

SCHEMA = (
    "CREATE TABLE IF NOT EXISTS model_provenance ("
    "id INTEGER PRIMARY KEY AUTOINCREMENT, "
    "artifact TEXT NOT NULL, sha256 TEXT NOT NULL, "
    "version TEXT NOT NULL, owner TEXT NOT NULL, "
    "source TEXT NOT NULL, registered_utc TEXT NOT NULL)"
)


def register_from_manifest(version, owner, source):
    """Sirf VERIFIED manifest ke artifacts register hote hain."""
    result = verify_manifest()
    if not result["integrity_ok"]:
        raise RuntimeError("Refusing to register: " + result["reason"])
    manifest = json.loads(MANIFEST.read_text())
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    con = sqlite3.connect(DB)
    added = 0
    try:
        con.execute(SCHEMA)
        for rel, meta in manifest["artifacts"].items():
            row = con.execute(
                "SELECT 1 FROM model_provenance WHERE artifact=? AND sha256=?",
                (rel, meta["sha256"])).fetchone()
            if row is None:
                con.execute(
                    "INSERT INTO model_provenance "
                    "(artifact, sha256, version, owner, source, registered_utc) "
                    "VALUES (?,?,?,?,?,?)",
                    (rel, meta["sha256"], version, owner, source, now))
                added += 1
        con.commit()
    finally:
        con.close()
    return added


def provenance_check():
    """Har signed artifact ka matching provenance record hai ya nahi (fail-closed)."""
    out = {"provenance_found": False, "missing": [], "records": 0}
    try:
        manifest = json.loads(MANIFEST.read_text())
    except Exception:
        out["missing"] = ["manifest unreadable"]
        return out
    if not DB.exists():
        out["missing"] = list(manifest["artifacts"])
        return out
    con = sqlite3.connect(DB)
    try:
        for rel, meta in manifest["artifacts"].items():
            row = con.execute(
                "SELECT 1 FROM model_provenance WHERE artifact=? AND sha256=?",
                (rel, meta["sha256"])).fetchone()
            if row is None:
                out["missing"].append(rel)
        out["records"] = con.execute(
            "SELECT COUNT(*) FROM model_provenance").fetchone()[0]
    except sqlite3.Error as e:
        out["missing"] = ["db error: " + type(e).__name__]
        return out
    finally:
        con.close()
    out["provenance_found"] = not out["missing"]
    return out
