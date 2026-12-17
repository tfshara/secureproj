import base64
import hashlib
import hmac
import json
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization

BASE = Path(__file__).resolve().parent
ROOT = BASE.parent


def calculate_hash(file_path):
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def canonical_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def verify_manifest(manifest_path=BASE / "manifest.json",
                    sig_path=BASE / "manifest.sig",
                    pubkey_path=BASE / "trusted_public_key.pem",
                    root=ROOT):
    result = {"integrity_ok": False, "reason": "",
              "failed_files": [], "checked_files": 0}

    # Fail-closed: kuch bhi missing ho to integrity_ok False
    try:
        manifest = json.loads(Path(manifest_path).read_text())
        sig = base64.b64decode(Path(sig_path).read_text())
        pub = serialization.load_pem_public_key(Path(pubkey_path).read_bytes())
    except Exception as e:
        result["reason"] = "manifest/signature/key unavailable: " + type(e).__name__
        return result

    try:
        pub.verify(sig, canonical_bytes(manifest))
    except InvalidSignature:
        result["reason"] = "manifest signature invalid"
        return result

    for rel, meta in manifest["artifacts"].items():
        path = root / rel
        if not path.exists():
            result["failed_files"].append({"file": rel, "problem": "missing"})
            continue
        if not hmac.compare_digest(calculate_hash(path), meta["sha256"]):
            result["failed_files"].append({"file": rel, "problem": "hash mismatch"})

    result["checked_files"] = len(manifest["artifacts"])
    if result["failed_files"]:
        result["reason"] = "artifact hash mismatch or missing file"
    else:
        result["integrity_ok"] = True
        result["reason"] = "all artifacts match signed manifest"
    return result


if __name__ == "__main__":
    print(json.dumps(verify_manifest(), indent=2))
