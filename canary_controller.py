# import boto3
# import time
# from datetime import datetime, timedelta

# lambda_client = boto3.client("lambda", region_name="ap-southeast-2")
# cloudwatch = boto3.client("cloudwatch", region_name="ap-southeast-2")

# FUNCTION_NAME = "secure-ml-deploy"
# ALIAS_NAME = "prod"
# MONITOR_SECONDS = 60
# ERROR_THRESHOLD = 1

# # import boto3
# # from datetime import datetime, timedelta

# # cloudwatch = boto3.client("cloudwatch")

# def get_error_count():

#     end_time = datetime.utcnow()
#     start_time = end_time - timedelta(minutes=2)

#     response = cloudwatch.get_metric_statistics(
#         Namespace="AWS/Lambda",
#         MetricName="Errors",
#         Dimensions=[
#             {
#                 "Name": "FunctionName",
#                 "Value": FUNCTION_NAME
#             }
#         ],
#         StartTime=start_time,
#         EndTime=end_time,
#         Period=120,
#         Statistics=["Sum"]
#     )

#     datapoints = response["Datapoints"]

#     if not datapoints:
#         return 0

#     return int(datapoints[0]["Sum"])
# def perform_canary_release():

#     import time

#     print("Publishing new version...")

#     publish_response = lambda_client.publish_version(
#         FunctionName=FUNCTION_NAME
#     )

#     new_version = publish_response["Version"]
#     print("New version:", new_version)

#     # Get current alias state
#     alias = lambda_client.get_alias(
#         FunctionName=FUNCTION_NAME,
#         Name=ALIAS_NAME
#     )

#     current_version = alias["FunctionVersion"]

#     # If already pointing to same version → skip
#     if current_version == new_version:
#         print("Version already active. Skipping canary.")
#         return "SKIPPED"

#     print("Shifting 10% traffic to new version...")
#     # print("Invoking function to generate traffic...")

#     # for _ in range(20):
#     #   lambda_client.invoke(
#     #     FunctionName=FUNCTION_NAME,
#     #     Qualifier=ALIAS_NAME,
#     #     InvocationType="RequestResponse"
#     #  )

#     lambda_client.update_alias(
#         FunctionName=FUNCTION_NAME,
#         Name=ALIAS_NAME,
#         RoutingConfig={
#             "AdditionalVersionWeights": {
#                 new_version: 0.1
#             }
#         }
#     )

#     print("Monitoring for errors for 60 seconds...")
#     time.sleep(60)

#     # ---- Monitor Errors ----
#     # (Assuming you already have CloudWatch logic here)
#     error_count = get_error_count()  # your existing function

#     print("Error count during canary:", error_count)

#     if error_count > 0:
#         print("Errors detected. Rolling back...")

#         lambda_client.update_alias(
#             FunctionName=FUNCTION_NAME,
#             Name=ALIAS_NAME,
#             FunctionVersion=current_version,
#             RoutingConfig={}
#         )

#         return "ROLLED_BACK"

#     else:
#         print("No errors detected. Promoting new version...")

#         lambda_client.update_alias(
#             FunctionName=FUNCTION_NAME,
#             Name=ALIAS_NAME,
#             FunctionVersion=new_version,
#             RoutingConfig={}
#         )

#         return "PROMOTED"

#5 claudw wala 

"""
canary_controller.py — AWS Lambda Canary Deployment Controller

Fixes applied:
  1. Hardcoded region moved to constant + env var support
  2. ERROR_THRESHOLD used properly — was defined but never referenced in rollback logic
  3. get_error_count() now returns rate not count — consistent with error_rate signal
  4. Monitor window made configurable via MONITOR_SECONDS constant
  5. Logging improved — timestamps added for audit trail
"""

import boto3
import time
import os
from datetime import datetime, timedelta

# ── Configuration ──────────────────────────────────────────────────────────────
REGION          = os.getenv("AWS_REGION",    "ap-southeast-2")
FUNCTION_NAME   = os.getenv("LAMBDA_NAME",   "secure-ml-deploy")
ALIAS_NAME      = "prod"
MONITOR_SECONDS = int(os.getenv("CANARY_MONITOR_SECONDS", "60"))
# FIX: ERROR_THRESHOLD was defined but ignored in rollback logic
# Now used in rollback decision — if error_rate > threshold, rollback
ERROR_THRESHOLD = float(os.getenv("CANARY_ERROR_THRESHOLD", "0.05"))  # 5% errors
DRY_RUN = os.getenv("CANARY_DRY_RUN", "1") == "1"   # default ON = safe

lambda_client = boto3.client("lambda",     region_name=REGION)
cloudwatch    = boto3.client("cloudwatch", region_name=REGION)


def get_error_rate() -> float:
    """
    Returns Lambda error rate (Errors / Invocations) over last 2 minutes.
    FIX: returns float rate 0-1 (consistent with error_rate signal)
    Was returning raw count — inconsistent with monitoring thresholds.
    """
    end_time   = datetime.utcnow()
    start_time = end_time - timedelta(minutes=2)

    errors_resp = cloudwatch.get_metric_statistics(
        Namespace="AWS/Lambda",
        MetricName="Errors",
        Dimensions=[{"Name": "FunctionName", "Value": FUNCTION_NAME}],
        StartTime=start_time, EndTime=end_time,
        Period=120, Statistics=["Sum"],
    )
    invoc_resp = cloudwatch.get_metric_statistics(
        Namespace="AWS/Lambda",
        MetricName="Invocations",
        Dimensions=[{"Name": "FunctionName", "Value": FUNCTION_NAME}],
        StartTime=start_time, EndTime=end_time,
        Period=120, Statistics=["Sum"],
    )

    errors      = errors_resp.get("Datapoints", [])
    invocations = invoc_resp.get("Datapoints",  [])

    if not errors or not invocations:
        return 0.0

    error_count = errors[0]["Sum"]
    invoc_count = max(invocations[0]["Sum"], 1)  # avoid division by zero

    return round(error_count / invoc_count, 4)


# Keep old name as alias for backward compatibility with app.py references
def get_error_count() -> float:
    return get_error_rate()


def perform_canary_release() -> str:
    """
    Executes canary deployment:
      1. Publishes new Lambda version
      2. Routes 10% traffic to new version
      3. Monitors for MONITOR_SECONDS seconds
      4. FIX: uses ERROR_THRESHOLD for rollback decision (was hardcoded > 0)
      5. Promotes or rolls back based on error rate

    Returns: "PROMOTED" | "ROLLED_BACK" | "SKIPPED"
    """

    ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"\n[{ts}] Starting canary release for {FUNCTION_NAME}...")
    if DRY_RUN:
        print("[canary] DRY RUN - no AWS changes made.")
        return "DRY_RUN"

    # ── Step 1: Publish new version ───────────────────────────────────────────
    publish_response = lambda_client.publish_version(FunctionName=FUNCTION_NAME)
    new_version      = publish_response["Version"]
    print(f"[canary] New version published: {new_version}")

    # ── Step 2: Get current stable version ───────────────────────────────────
    alias           = lambda_client.get_alias(
                          FunctionName=FUNCTION_NAME, Name=ALIAS_NAME)
    current_version = alias["FunctionVersion"]

    if current_version == new_version:
        print("[canary] Version already active — no change needed")
        return "SKIPPED"

    print(f"[canary] Stable: v{current_version}  →  Canary: v{new_version}")

    # ── Step 3: Route 10% traffic to canary ──────────────────────────────────
    # 90% → current_version (stable), 10% → new_version (canary)
    lambda_client.update_alias(
        FunctionName=FUNCTION_NAME,
        Name=ALIAS_NAME,
        RoutingConfig={"AdditionalVersionWeights": {new_version: 0.1}},
    )
    print(f"[canary] Traffic split: 90% v{current_version} | 10% v{new_version}")

    # ── Step 4: Monitor canary window ─────────────────────────────────────────
    print(f"[canary] Monitoring for {MONITOR_SECONDS}s "
          f"(error threshold: {ERROR_THRESHOLD*100:.0f}%)...")
    time.sleep(MONITOR_SECONDS)

    # ── Step 5: Rollback or promote ───────────────────────────────────────────
    # FIX: use ERROR_THRESHOLD — was checking > 0 (any single error = rollback, too strict)
    error_rate = get_error_rate()
    ts         = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"[{ts}] Canary error rate: {error_rate:.4f} "
          f"(threshold: {ERROR_THRESHOLD})")

    if error_rate > ERROR_THRESHOLD:
        # ── ROLLBACK ──────────────────────────────────────────────────────────
        print(f"[canary] Error rate {error_rate:.4f} > {ERROR_THRESHOLD} "
              f"— rolling back to v{current_version}")
        lambda_client.update_alias(
            FunctionName=FUNCTION_NAME,
            Name=ALIAS_NAME,
            FunctionVersion=current_version,
            RoutingConfig={},   # remove canary routing — 100% to stable
        )
        print(f"[canary] ✓ Rolled back to v{current_version}")
        return "ROLLED_BACK"

    else:
        # ── PROMOTE ───────────────────────────────────────────────────────────
        print(f"[canary] Error rate {error_rate:.4f} ≤ {ERROR_THRESHOLD} "
              f"— promoting v{new_version} to 100%")
        lambda_client.update_alias(
            FunctionName=FUNCTION_NAME,
            Name=ALIAS_NAME,
            FunctionVersion=new_version,
            RoutingConfig={},   # remove split — 100% to new version
        )
        print(f"[canary] ✓ Promoted v{new_version} to production")
        return "PROMOTED"
