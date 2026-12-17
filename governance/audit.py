import base64
import datetime
import hashlib
import json
import os
import threading
from pathlib import Path

from cryptography.hazmat.primitives import serialization

from supply_chain.integrity_checker import canonical_bytes

ROOT = Path(__file__).resolve().parent.parent
AUDIT_FILE = ROOT / "audit_log.jsonl"
HEAD_FILE = ROOT / "audit_head.json"
PUBKEY = ROOT / "supply_chain" / "trusted_public_key.pem"
PRIV = Path(os.getenv("SECUREML_SIGNING_KEY",
            Path.home() / ".secureml_keys" / "signing_private.pem"))
GENESIS = "0" * 64
_lock = threading.Lock()


def _sha(obj):
    return hashlib.sha256(canonical_bytes(obj)).hexdigest()


def _last_entry():
    last = None
    if AUDIT_FILE.exists():
        with open(AUDIT_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    last = json.loads(line)
    return last


def _sign_head(seq, entry_hash):
    """Chain ke aakhri entry par signature (truncation pakadne ke liye)."""
    if not PRIV.exists():
        return False
    key = serialization.load_pem_private_key(PRIV.read_bytes(), password=None)
    payload = {"seq": seq, "entry_hash": entry_hash}
    sig = key.sign(canonical_bytes(payload))
    payload["signature"] = base64.b64encode(sig).decode()
    HEAD_FILE.write_text(json.dumps(payload))
    return True


def append_audit(event, data=None, actor="system"):
    with _lock:
        last = _last_entry()
        entry = {
            "seq": (last["seq"] + 1) if last else 1,
            "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "actor": actor,
            "event": event,
            "data": json.loads(json.dumps(data or {}, default=str)),
            "prev_hash": last["entry_hash"] if last else GENESIS,
        }
        entry["entry_hash"] = _sha(entry)
        with open(AUDIT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
        _sign_head(entry["seq"], entry["entry_hash"])
        return entry


def verify_chain():
    out = {"chain_ok": True, "entries": 0, "first_broken_seq": None,
           "reason": "", "head": "not checked"}
    prev = GENESIS
    last_seq, last_hash = 0, GENESIS
    if AUDIT_FILE.exists():
        with open(AUDIT_FILE, "r", encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if not line.strip():
                    continue
                try:
                    e = json.loads(line)
                    stored = e.pop("entry_hash")
                    ok = (e["prev_hash"] == prev and _sha(e) == stored)
                except Exception:
                    ok, stored, e = False, None, {"seq": n}
                if not ok:
                    out.update(chain_ok=False, first_broken_seq=e.get("seq", n),
                               reason="entry modified or chain link broken")
                    return out
                prev = stored
                out["entries"] += 1
                last_seq, last_hash = e["seq"], stored

    if out["entries"] == 0 and not HEAD_FILE.exists():
        out["head"] = "no entries"
        return out
    if not HEAD_FILE.exists():
        out["head"] = "missing (truncation cannot be ruled out)"
        return out
    try:
        head = json.loads(HEAD_FILE.read_text())
        pub = serialization.load_pem_public_key(PUBKEY.read_bytes())
        pub.verify(base64.b64decode(head["signature"]),
                   canonical_bytes({"seq": head["seq"],
                                    "entry_hash": head["entry_hash"]}))
    except Exception:
        out.update(chain_ok=False, head="INVALID", reason="signed head invalid")
        return out
    if head["seq"] != last_seq or head["entry_hash"] != last_hash:
        out.update(chain_ok=False, head="MISMATCH",
                   reason="log is shorter or different than signed head (truncation/rollback)")
        return out
    out["head"] = "valid"
    return out
