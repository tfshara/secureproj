"""Train/evaluate the existing example workload; not the risk classifier."""
import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import joblib
import numpy as np
from sklearn.datasets import load_breast_cancer
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "security_reports"
BASELINE = OUT / "ml_baseline_evaluation.json"
CURRENT = OUT / "ml_current_evaluation.json"
BASELINE_MODEL = OUT / "workload_baseline.pkl"
CANDIDATE_MODEL = OUT / "workload_candidate.pkl"


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_json(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _fit_and_evaluate(n_estimators=100):
    data = load_breast_cancer()
    X, y = data.data, data.target
    train_idx, test_idx = train_test_split(
        np.arange(len(y)), test_size=0.2, random_state=42
    )
    model = RandomForestClassifier(
        n_estimators=n_estimators, random_state=42
    )
    start = time.perf_counter()
    model.fit(X[train_idx], y[train_idx])
    training_time = time.perf_counter() - start

    probabilities = model.predict_proba(X[test_idx])
    confidence = np.max(probabilities, axis=1)
    # Natural-log entropy, consistent with the previous workload implementation.
    entropy = -np.mean(np.sum(
        probabilities * np.log(np.maximum(probabilities, 1e-15)), axis=1
    ))
    metrics = {
        "accuracy": float(model.score(X[test_idx], y[test_idx])),
        "training_time": float(training_time),
        "confidence_variance": float(np.var(confidence)),
        "entropy": max(0.0, float(entropy)),
    }
    fingerprint = hashlib.sha256(
        X.astype("<f8").tobytes() + y.astype("<i8").tobytes()
        + test_idx.astype("<i8").tobytes()
    ).hexdigest()
    evaluation_info = {
        "dataset": "scikit-learn breast cancer example workload",
        "evaluation_fingerprint": fingerprint,
        "training_samples": len(train_idx),
        "test_samples": len(test_idx),
        "settings": {"algorithm": "RandomForestClassifier",
                     "n_estimators": n_estimators, "random_state": 42},
    }
    return model, metrics, evaluation_info


def train_model():
    """Preserve the original callable interface for local metric testing."""
    return _fit_and_evaluate()[1]


def evaluate_candidate(init_baseline=False, n_estimators=100):
    if n_estimators < 1:
        raise ValueError("n_estimators must be positive.")
    if init_baseline and BASELINE.exists():
        raise SystemExit("Baseline already exists. Use a normal evaluation; it will not overwrite the baseline.")
    if not init_baseline and not BASELINE.is_file():
        raise SystemExit("Run once with --init-baseline first.")
    OUT.mkdir(parents=True, exist_ok=True)
    model, metrics, info = _fit_and_evaluate(n_estimators)
    tmp = CANDIDATE_MODEL.with_suffix(".tmp")
    joblib.dump(model, tmp)
    tmp.replace(CANDIDATE_MODEL)
    record = {
        "evaluation_id": uuid4().hex,
        "evaluated_utc": datetime.now(timezone.utc).isoformat(),
        "source": "measured_holdout_evaluation",
        **info,
        "metrics": metrics,
        "artifact": CANDIDATE_MODEL.name,
        "artifact_sha256": _sha256(CANDIDATE_MODEL),
    }
    if init_baseline:
        baseline_tmp = BASELINE_MODEL.with_suffix(".tmp")
        baseline_tmp.write_bytes(CANDIDATE_MODEL.read_bytes())
        baseline_tmp.replace(BASELINE_MODEL)
        reference = dict(record, artifact=BASELINE_MODEL.name,
                         artifact_sha256=_sha256(BASELINE_MODEL))
        _write_json(BASELINE, reference)
    _write_json(CURRENT, record)
    from monitoring.ml_behaviour import load_measured_metrics
    signals = load_measured_metrics()
    print(json.dumps(signals, indent=2))
    print("Current evidence:", CURRENT)
    print("Reference evidence:", BASELINE)
    print("Workload candidate is local only; deploy it after artifact-signing integration.")
    return signals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--init-baseline", action="store_true",
                        help="One-time creation of a measured reference evaluation")
    parser.add_argument("--n-estimators", type=int, default=100)
    args = parser.parse_args()
    evaluate_candidate(args.init_baseline, args.n_estimators)
