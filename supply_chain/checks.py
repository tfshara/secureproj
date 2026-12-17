import datetime
import json

from supply_chain.dependency_scanner import REPORT
from supply_chain.integrity_checker import verify_manifest
from supply_chain.provenance import provenance_check

MAX_REPORT_AGE_HOURS = 24 * 7


def run_supply_chain_checks():
    """Feature 2 (policy engine) isi dict ko padhega."""
    integrity = verify_manifest()
    prov = provenance_check()
    facts = {
        "integrity_ok": integrity["integrity_ok"],
        "integrity_detail": integrity,
        "provenance_found": prov["provenance_found"],
        "provenance_detail": prov,
        "scan_available": False,
        "vuln_count": None,
        "vulnerable_packages": [],
        "scan_note": "",
    }
    try:
        report = json.loads(REPORT.read_text())
        scanned = datetime.datetime.fromisoformat(report["scanned_utc"])
        age_h = (datetime.datetime.now(datetime.timezone.utc) - scanned).total_seconds() / 3600
        if not report.get("scan_available"):
            facts["scan_note"] = "last scan failed"
        elif age_h > MAX_REPORT_AGE_HOURS:
            facts["scan_note"] = "scan report is stale"
        else:
            facts["scan_available"] = True
            facts["vuln_count"] = report["vuln_count"]
            facts["vulnerable_packages"] = report["vulnerable_packages"]
    except Exception as e:
        facts["scan_note"] = "no scan report: " + type(e).__name__
    return facts


if __name__ == "__main__":
    print(json.dumps(run_supply_chain_checks(), indent=2, default=str))
