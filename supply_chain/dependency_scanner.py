import datetime
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / "security_reports"
REPORT = REPORT_DIR / "dependency_audit.json"
RAW = REPORT_DIR / "pip_audit_raw.json"


def _now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def run_audit():
    """pip-audit chalake summary report save karta hai (internet chahiye)."""
    REPORT_DIR.mkdir(exist_ok=True)
    if RAW.exists():
        RAW.unlink()
    cmd = [sys.executable, "-m", "pip_audit", "-f", "json", "-o", str(RAW),
           "--progress-spinner", "off"]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=str(ROOT))

    # exit code 0 = clean, 1 = vulnerabilities mili, baaki = scan fail hua
    if proc.returncode not in (0, 1) or not RAW.exists():
        summary = {"scan_available": False, "scanned_utc": _now(),
                   "error": (proc.stderr or proc.stdout or "unknown")[-500:]}
    else:
        data = json.loads(RAW.read_text())
        deps = data.get("dependencies", []) if isinstance(data, dict) else data
        vulnerable = []
        total = 0
        for d in deps:
            vulns = d.get("vulns", [])
            if vulns:
                total += len(vulns)
                vulnerable.append({
                    "package": d.get("name"),
                    "version": d.get("version"),
                    "vuln_ids": [v.get("id") for v in vulns],
                    "fix_versions": sorted({fv for v in vulns
                                            for fv in v.get("fix_versions", [])}),
                })
        summary = {"scan_available": True, "scanned_utc": _now(),
                   "packages_scanned": len(deps), "vuln_count": total,
                   "vulnerable_packages": vulnerable}

    REPORT.write_text(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    print(json.dumps(run_audit(), indent=2))
