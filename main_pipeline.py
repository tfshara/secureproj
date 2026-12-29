# import sys
# import joblib

# from training.train_model import train_model
# from monitoring.ml_behaviour import analyze_ml_behaviour
# from monitoring.cloud_monitor import monitor_cloud
# from governance.deployment_controller import deployment_decision
# from governance.logger import log_event
# from canary_controller import perform_canary_release


# def run_pipeline():

#     print("\n--- Production Deployment Gate ---")

#     # Load trained risk model
#     risk_model = joblib.load("risk_model.pkl")
#     feature_names = risk_model.feature_names_in_

#     # -----------------------------
#     # Collect ML Behaviour Signals
#     # -----------------------------
#     metrics = train_model()
#     ml_behavior = analyze_ml_behaviour(metrics)
#     import json

#     with open("ml_signals.json", "w") as f:
#        json.dump(ml_behavior, f)
#     with open("ml_history.json", "w") as f:
#        json.dump({"accuracy": metrics["accuracy"]}, f)

#     # -----------------------------
#     # Collect Cloud Security Signals
#     # -----------------------------
#     cloud_signals = monitor_cloud()

#     # Combine signals
#     combined = {**ml_behavior, **cloud_signals}

#     sample = [combined.get(feature, 0) for feature in feature_names]

#     # -----------------------------
#     # Policy Override
#     # -----------------------------
#     if cloud_signals.get("dataset_public", 0) == 1:

#         risk_probability = 1.0
#         decision = "BLOCKED_POLICY"

#     else:

#         risk_probability = risk_model.predict_proba([sample])[0][1]
#         decision = deployment_decision(risk_probability)

#     # -----------------------------
#     # Print Evaluation
#     # -----------------------------
#     print("\nCurrent Deployment Evaluation")

#     print("ML Metrics:", ml_behavior)
#     print("Cloud Signals:", cloud_signals)

#     print("Risk Probability:", risk_probability)
#     print("Deployment Decision:", decision)

#     # -----------------------------
#     # Logging
#     # -----------------------------
#     log_event(ml_behavior, cloud_signals, risk_probability, decision)

#     # -----------------------------
#     # CI/CD Deployment Gate
#     # -----------------------------
#     if decision == "DEPLOY":

#         print("\nPipeline Status: APPROVED")

#         result = perform_canary_release()

#         print("Canary Result:", result)

#     else:

#         print("\nPipeline Status: BLOCKED")

#         sys.exit(1)

#     return {
#         "decision": decision,
#         "risk_probability": float(risk_probability)
#     }


# if __name__ == "__main__":

#     result = run_pipeline()

#     print("\nFinal Result:")
#     print(result)


import sys
import requests
from governance.deployment_controller import deployment_decision
from governance.logger import log_event
from canary_controller import perform_canary_release

def run_pipeline():
    print("\n--- Production Deployment Gate ---")

    # ═══════════════════════════════════════════════════════
    # CALL app.py API — same signals as dashboard
    # Previously: main_pipeline ran train_model() separately
    # which gave different values every time.
    # Now: one API call gives signals + risk score, both
    # terminal and dashboard show identical numbers.
    # ═══════════════════════════════════════════════════════
    try:
        response = requests.post(
            "http://127.0.0.1:5000/api/pipeline/run",
            json={},
            timeout=30
        )
        result = response.json()
        if not response.ok or "risk_score" not in result:
            print("Pipeline Status: BLOCKED —", result.get("message", "assessment unavailable"))
            return {"decision": "BLOCK", "risk_probability": None}
    except Exception as e:
        print(f"ERROR: Cannot reach app.py — is Flask running? ({e})")
        sys.exit(1)

    # Unpack
    signals          = result["signals"]
    risk_probability = result["risk_score"]
    decision         = result["decision"]   # DEPLOY / REVIEW / BLOCK

    # Separate for display
    ml_keys    = ["accuracy", "accuracy_drift", "confidence_variance",
                  "entropy", "training_time"]
    cloud_keys = ["dataset_public", "permission_change",
                  "latency_spike", "error_rate", "throttle_count"]

    ml_behavior   = {k: signals[k] for k in ml_keys    if k in signals}
    cloud_signals = {k: signals[k] for k in cloud_keys if k in signals}

    # Print — these now match dashboard exactly
    print("\nCurrent Deployment Evaluation")
    print("ML Metrics:",    ml_behavior)
    print("Cloud Signals:", cloud_signals)
    print("Risk Probability:", risk_probability)
    print("Deployment Decision:", decision)

    # An incomplete assessment is already recorded by the Flask audit path.
    # Do not cast None to float or attempt a canary.
    if risk_probability is None:
        print("Full risk score unavailable. No deployment attempted.")
        return {"decision": decision, "risk_probability": None}

    # Logging
    log_event(ml_behavior, cloud_signals, risk_probability, decision)

    # CI/CD Gate
    if decision == "DEPLOY":
        print("\nPipeline Status: APPROVED")
        canary_result = perform_canary_release()
        print("Canary Result:", canary_result)
    else:
        print("\nPipeline Status: BLOCKED")
        sys.exit(1)

    return {
        "decision":         decision,
        "risk_probability": float(risk_probability)
    }

if __name__ == "__main__":
    result = run_pipeline()
    print("\nFinal Result:")
    print(result)
    if result.get("decision") != "DEPLOY":
        sys.exit(1)
