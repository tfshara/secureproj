import datetime
import os
import threading

from supply_chain.integrity_checker import verify_manifest

MAX_AGE_SECONDS = int(os.getenv("DEPLOY_DECISION_MAX_AGE", "300"))
_lock = threading.Lock()
_last = {"decision": None, "time": None}


def _now():
    return datetime.datetime.now(datetime.timezone.utc)


def record_assessment(result):
    """Har risk assessment ke baad latest decision yaad rakhta hai."""
    with _lock:
        _last["decision"] = result.get("decision")
        _last["time"] = _now()
    return result


def _deny(reason):
    try:
        from governance.audit import append_audit
        append_audit("deploy_denied", {"reason": reason})
    except Exception:
        pass
    return False, reason


def check_deploy_allowed():
    """(allowed, reason). Fail-closed: shak ho to deploy nahi."""
    integrity = verify_manifest()
    if not integrity["integrity_ok"]:
        return _deny("Deployment blocked: artifact integrity failed (" + integrity["reason"] + ")")
    with _lock:
        decision, stamp = _last["decision"], _last["time"]
    if decision is None or stamp is None:
        return _deny("Deployment blocked: no recent risk assessment. Run an assessment first.")
    age = (_now() - stamp).total_seconds()
    if age > MAX_AGE_SECONDS:
        return _deny("Deployment blocked: last assessment is %d s old (limit %d s). Run it again."
                     % (age, MAX_AGE_SECONDS))
    if decision != "DEPLOY":
        return _deny("Deployment blocked: latest assessment decision is " + str(decision))
    return True, "ok"
