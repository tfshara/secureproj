# import numpy as np
# import json
# import os

# def analyze_ml_behaviour(metrics):

#     # ---------------------------
#     # Load previous accuracy
#     # ---------------------------
#     prev_acc = metrics["accuracy"]  # fallback

#     if os.path.exists("ml_history.json"):
#         with open("ml_history.json") as f:
#             prev_acc = json.load(f).get("accuracy", prev_acc)

#     # ---------------------------
#     # Drift calculation
#     # ---------------------------
#     accuracy_drift = abs(metrics["accuracy"] - prev_acc)  # ← add abs()

#     # # ---------------------------
#     # # Entropy (stable version)
#     # # ---------------------------
#     # entropy = min(1.0, metrics["confidence_variance"] * 10)
    

#     return {
#         "accuracy": metrics["accuracy"],
#         "accuracy_drift": accuracy_drift,
#         "confidence_variance": metrics["confidence_variance"],
#         "entropy": metrics["entropy"],
#         "training_time": metrics["training_time"]
#     }

import numpy as np
import json
import os

def analyze_ml_behaviour(metrics):

    # Load previous accuracy
    prev_acc = metrics["accuracy"]
    if os.path.exists("ml_history.json"):
        with open("ml_history.json") as f:
            prev_acc = json.load(f).get("accuracy", prev_acc)

    # Drift (directional)
    accuracy_drift = prev_acc - metrics["accuracy"]

    # Use REAL training time (no fake scaling)
    training_time = round(metrics["training_time"], 4)

    # Save current accuracy for next run
    with open("ml_history.json", "w") as f:
      json.dump({
        "accuracy":            metrics["accuracy"],
        "confidence_variance": metrics["confidence_variance"],
        "entropy":             metrics["entropy"],
        "training_time":       metrics["training_time"]
    }, f)

    return {
        "accuracy": round(metrics["accuracy"], 4),
        "accuracy_drift": round(accuracy_drift, 4),
        "confidence_variance": metrics["confidence_variance"],
        "entropy": metrics["entropy"],
        "training_time": training_time
    }