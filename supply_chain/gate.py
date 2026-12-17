import sys

from supply_chain.integrity_checker import verify_manifest


def enforce_integrity(exit_on_fail=True):
    """Model load hone se PEHLE call karo. Fail hone par process band (fail-closed)."""
    result = verify_manifest()
    if result["integrity_ok"]:
        print("[supply_chain] OK:", result["checked_files"],
              "artifacts verified against signed manifest")
        return result

    print("[supply_chain] BLOCKED_POLICY:", result["reason"])
    for f in result["failed_files"]:
        print("   -", f["file"], ":", f["problem"])
    if exit_on_fail:
        sys.exit(1)
    return result
