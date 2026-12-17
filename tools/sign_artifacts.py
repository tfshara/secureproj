import base64
import datetime
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import sklearn
import xgboost
from cryptography.hazmat.primitives import serialization

from supply_chain.integrity_checker import calculate_hash, canonical_bytes

ARTIFACTS = [
    "industry_model.pkl",
    "iso_forest.pkl",
    "risk_features.pkl",
    "risk_model.pkl",
    "risk_model_hybrid.pkl",
    "risk_model_rf.pkl",
    "risk_model_xgb.pkl",
    "risk_threshold.pkl",
    "package/risk_model.pkl",
]

PRIV = Path(os.getenv("SECUREML_SIGNING_KEY",
            Path.home() / ".secureml_keys" / "signing_private.pem"))

entries = {}
for rel in ARTIFACTS:
    p = Path(rel)
    if not p.exists():
        raise SystemExit("Missing artifact: " + rel)
    entries[rel] = {"sha256": calculate_hash(p), "size": p.stat().st_size}

manifest = {
    "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "libraries": {"xgboost": xgboost.__version__,
                  "scikit-learn": sklearn.__version__},
    "artifacts": entries,
}

key = serialization.load_pem_private_key(PRIV.read_bytes(), password=None)
sig = key.sign(canonical_bytes(manifest))

Path("supply_chain/manifest.json").write_text(json.dumps(manifest, indent=2))
Path("supply_chain/manifest.sig").write_text(base64.b64encode(sig).decode())
print("Signed", len(entries), "artifacts")
