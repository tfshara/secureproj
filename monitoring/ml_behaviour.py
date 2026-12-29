"""Read measured, artifact-associated ML evidence; never invent fallback values."""
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "security_reports"


class MetricsUnavailable(Exception):
    """The real evaluation cannot be used for a live assessment."""


def _read_verified_record(record_name, artifact_name):
    try:
        record = json.loads((OUT / record_name).read_text(encoding="utf-8"))
        if record["source"] != "measured_holdout_evaluation":
            raise ValueError("not a measured evaluation")
        if record["artifact"] != artifact_name:
            raise ValueError("unexpected artifact filename")
        digest = hashlib.sha256()
        with (OUT / artifact_name).open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        if digest.hexdigest() != record["artifact_sha256"]:
            raise ValueError("artifact hash does not match evaluation")
        if not record["evaluation_id"] or not record["evaluated_utc"] or not record["evaluation_fingerprint"]:
            raise ValueError("missing evaluation identity")
        if (not isinstance(record.get("dataset"), str) or not record["dataset"]
                or not isinstance(record.get("test_samples"), int)
                or isinstance(record["test_samples"], bool) or record["test_samples"] < 1):
            raise ValueError("missing or invalid evaluation metadata")
        metrics = record["metrics"]
        if not isinstance(metrics, dict):
            raise ValueError("invalid metrics record")
        for name in ("accuracy", "confidence_variance", "entropy", "training_time"):
            value = metrics[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError("invalid measured metric: " + name)
            if value < 0 or (name != "training_time" and value > 1):
                raise ValueError("out-of-range measured metric: " + name)
        return record
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise MetricsUnavailable("Cannot use " + record_name + ": " + str(exc)) from exc


def load_measured_metrics():
    baseline = _read_verified_record("ml_baseline_evaluation.json", "workload_baseline.pkl")
    current = _read_verified_record("ml_current_evaluation.json", "workload_candidate.pkl")
    if baseline["evaluation_fingerprint"] != current["evaluation_fingerprint"]:
        raise MetricsUnavailable("Baseline and candidate were evaluated on different test data.")
    reference = float(baseline["metrics"]["accuracy"])
    metrics = {k: float(current["metrics"][k]) for k in
               ("accuracy", "confidence_variance", "entropy", "training_time")}
    # Only performance degradation, in the risk model's expected non-negative range.
    metrics["accuracy_drift"] = max(0.0, reference - metrics["accuracy"])
    metrics["ml_evidence"] = {
        "source": "measured_holdout_evaluation",
        "dataset": current["dataset"],
        "evaluation_id": current["evaluation_id"],
        "evaluated_utc": current["evaluated_utc"],
        "artifact_sha256": current["artifact_sha256"],
        "baseline_evaluation_id": baseline["evaluation_id"],
        "baseline_accuracy": reference,
        "test_samples": current["test_samples"],
        "note": "Local workload evaluation; not live labelled production inference."
    }
    return metrics
