# """
# aws_signals.py  — place this in your secureproj/ root folder
# Fetches real AWS signals using the exact field names your risk_engine.py expects:
#   dataset_public, permission_change, cpu_spike, abnormal_retraining
# """

# import os
# import boto3
# import datetime
# from dotenv import load_dotenv

# load_dotenv()

# REGION        = os.getenv("AWS_REGION",          "us-east-1")
# PIPELINE_NAME = os.getenv("CODEPIPELINE_NAME",   "my-ml-pipeline")
# S3_BUCKET     = os.getenv("S3_BUCKET",           "my-ml-datasets")


# def fetch_all_signals() -> dict:
#     """
#     Returns a dict with keys matching what risk_engine.compute_risk() expects.
#     Safe fallback to 0 if any AWS call fails.
#     """
#     return {
#         # Cloud security signals (used by risk_engine.py)
#         "dataset_public":      _dataset_public(),
#         "permission_change":   _permission_change(),
#         "cpu_spike":           _cpu_spike(),
#         "abnormal_retraining": _abnormal_retraining(),

#         # ML behaviour signals (these come from your breast cancer model run)
#         # They default to 0 here — the dashboard sliders let you set them manually
#         # OR connect your training script to write them to a file (see README)
#         "accuracy_drift":      _read_ml_signal("accuracy_drift",     0.0),
#         "prediction_entropy":  _read_ml_signal("prediction_entropy",  0.0),
#         "confidence_variance": _read_ml_signal("confidence_variance", 0.0),
#         "training_time":       _read_ml_signal("training_time",       0.0),
#         "model_access_count":  _pipeline_execution_count(),
#     }


# # ── CloudWatch — CPU spike ────────────────────────────────────────────────────

# def _cpu_spike() -> float:
#     try:
#         cw    = boto3.client("cloudwatch", region_name=REGION)
#         end   = datetime.datetime.utcnow()
#         start = end - datetime.timedelta(minutes=5)
#         resp  = cw.get_metric_statistics(
#             Namespace="AWS/EC2", MetricName="CPUUtilization",
#             Dimensions=[{"Name": "InstanceId", "Value": "YOUR_INSTANCE_ID"}], StartTime=start, EndTime=end,
#             Period=300, Statistics=["Average"],
#         )
#         pts = resp.get("Datapoints", [])
#         if not pts:
#             return 0.0
#         avg = sum(p["Average"] for p in pts) / len(pts)
#         return round(avg / 100.0, 4)
#     except Exception as e:
#         print(f"[aws_signals] cpu_spike error: {e}")
#         return 0.0


# # ── CloudTrail — IAM permission changes ───────────────────────────────────────

# def _permission_change() -> int:
#     IAM_EVENTS = {
#         "CreateRole", "DeleteRole", "AttachRolePolicy", "DetachRolePolicy",
#         "PutRolePolicy", "DeleteRolePolicy", "CreatePolicy", "DeletePolicy",
#     }
#     try:
#         ct    = boto3.client("cloudtrail", region_name=REGION)
#         end   = datetime.datetime.utcnow()
#         start = end - datetime.timedelta(minutes=15)
#         resp  = ct.lookup_events(
#             LookupAttributes=[{"AttributeKey": "EventSource", "AttributeValue": "iam.amazonaws.com"}],
#             StartTime=start, EndTime=end, MaxResults=50,
#         )
#         for event in resp.get("Events", []):
#             if event.get("EventName") in IAM_EVENTS:
#                 return 1
#         return 0
#     except Exception as e:
#         print(f"[aws_signals] permission_change error: {e}")
#         return 0


# # ── S3 — dataset public exposure ──────────────────────────────────────────────

# def _dataset_public() -> int:
#     try:
#         s3   = boto3.client("s3", region_name=REGION)
#         acl  = s3.get_bucket_acl(Bucket=S3_BUCKET)
#         for grant in acl.get("Grants", []):
#             uri = grant.get("Grantee", {}).get("URI", "")
#             if "AllUsers" in uri or "AuthenticatedUsers" in uri:
#                 return 1
#         try:
#             pab = s3.get_public_access_block(Bucket=S3_BUCKET)
#             cfg = pab.get("PublicAccessBlockConfiguration", {})
#             if not all([cfg.get("BlockPublicAcls", True), cfg.get("BlockPublicPolicy", True),
#                         cfg.get("IgnorePublicAcls", True), cfg.get("RestrictPublicBuckets", True)]):
#                 return 1
#         except Exception:
#             return 1   # no block config = potentially public
#         return 0
#     except Exception as e:
#         print(f"[aws_signals] dataset_public error: {e}")
#         return 0


# # ── CodePipeline — abnormal retraining / access count ─────────────────────────

# def _pipeline_execution_count() -> int:
#     """Number of pipeline runs in last 24h — used as model_access_count proxy."""
#     try:
#         import pytz
#         cp    = boto3.client("codepipeline", region_name=REGION)
#         resp  = cp.list_pipeline_executions(pipelineName=PIPELINE_NAME, maxResults=100)
#         cutoff = pytz.utc.localize(datetime.datetime.utcnow() - datetime.timedelta(hours=24))
#         return sum(1 for ex in resp.get("pipelineExecutionSummaries", [])
#                    if ex.get("startTime", cutoff) >= cutoff)
#     except Exception as e:
#         print(f"[aws_signals] pipeline_count error: {e}")
#         return 0


# def _abnormal_retraining() -> int:
#     """1 if more than 5 pipeline runs in last 24h (abnormal frequency)."""
#     return 1 if _pipeline_execution_count() > 5 else 0


# # ── ML signals from file (optional) ──────────────────────────────────────────
# # Your breast cancer model training script can write these to ml_signals.json
# # after training. If the file doesn't exist, defaults to 0 (dashboard sliders work instead).

# def _read_ml_signal(key: str, default: float) -> float:
#     import json
#     path = os.path.join(os.path.dirname(__file__), "ml_signals.json")
#     if not os.path.exists(path):
#         return default
#     try:
#         with open(path) as f:
#             return float(json.load(f).get(key, default))
#     except Exception:
#         return default

#4 walaaa

# import os
# import boto3
# import datetime
# from dotenv import load_dotenv

# load_dotenv()

# REGION        = os.getenv("AWS_REGION", "ap-southeast-2")
# PIPELINE_NAME = os.getenv("CODEPIPELINE_NAME", "seucre-ml-pipeline")
# S3_BUCKET     = os.getenv("S3_BUCKET", "ml-dataset-bucket-demo-unique123")
# LAMBDA_NAME   = os.getenv("LAMBDA_NAME", "secure-ml-deploy")  # ✅ NEW


# # def fetch_all_signals() -> dict:
# #     return {
# #         "dataset_public":      _dataset_public(),
# #         "permission_change":   _permission_change(),
# #         "cpu_spike":           _cpu_spike(),   # ✅ fixed
# #         "abnormal_retraining": _abnormal_retraining(),

# #         "accuracy_drift":      _read_ml_signal("accuracy_drift", 0.0),
# #         "prediction_entropy":  _read_ml_signal("prediction_entropy", 0.0),
# #         "confidence_variance": _read_ml_signal("confidence_variance", 0.0),
# #         "training_time":       _read_ml_signal("training_time", 0.0),
# #         "model_access_count":  _pipeline_execution_count(),
# #     }

# def fetch_all_signals() -> dict:
#     return {
#         "dataset_public":      _dataset_public(),
#         "permission_change":   _permission_change(),

#         "latency_spike":       _cpu_spike(),   # renamed
#         "error_rate":          _error_rate(),  # NEW
#         "throttle_count":      _throttle_count(),  # NEW

#         "abnormal_retraining": _abnormal_retraining(),
#         "model_access_count":  _pipeline_execution_count(),
#     }


# # ✅ FIXED — Lambda instead of EC2
# def _cpu_spike() -> float:
#     try:
#         cw = boto3.client("cloudwatch", region_name=REGION)

#         end = datetime.datetime.utcnow()
#         start = end - datetime.timedelta(minutes=5)

#         resp = cw.get_metric_statistics(
#             Namespace="AWS/Lambda",   # ✅ changed
#             MetricName="Duration",    # ✅ proxy for load
#             Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
#             StartTime=start,
#             EndTime=end,
#             Period=300,
#             Statistics=["Average"],
#         )

#         pts = resp.get("Datapoints", [])
#         if not pts:
#             return 0.0

#         avg = sum(p["Average"] for p in pts) / len(pts)

#         # normalize (tune if needed)
#         return round(min(avg / 1000.0, 1.0), 4)

#     except Exception as e:
#         print(f"[aws_signals] cpu_spike error: {e}")
#         return 0.0

# def _error_rate() -> float:
#     try:
#         cw = boto3.client("cloudwatch", region_name=REGION)

#         end = datetime.datetime.utcnow()
#         start = end - datetime.timedelta(minutes=5)

#         errors = cw.get_metric_statistics(
#             Namespace="AWS/Lambda",
#             MetricName="Errors",
#             Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
#             StartTime=start,
#             EndTime=end,
#             Period=300,
#             Statistics=["Sum"],
#         )

#         invocations = cw.get_metric_statistics(
#             Namespace="AWS/Lambda",
#             MetricName="Invocations",
#             Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
#             StartTime=start,
#             EndTime=end,
#             Period=300,
#             Statistics=["Sum"],
#         )

#         e = errors.get("Datapoints", [])
#         i = invocations.get("Datapoints", [])

#         if not e or not i:
#             return 0.0

#         return round(min(e[0]["Sum"] / max(i[0]["Sum"], 1), 1.0), 4)

#     except Exception as e:
#         print(f"[aws_signals] error_rate error: {e}")
#         return 0.0
    
# def _throttle_count() -> int:
#     try:
#         cw = boto3.client("cloudwatch", region_name=REGION)

#         end = datetime.datetime.utcnow()
#         start = end - datetime.timedelta(minutes=5)

#         resp = cw.get_metric_statistics(
#             Namespace="AWS/Lambda",
#             MetricName="Throttles",
#             Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
#             StartTime=start,
#             EndTime=end,
#             Period=300,
#             Statistics=["Sum"],
#         )

#         pts = resp.get("Datapoints", [])
#         if not pts:
#             return 0

#         return int(pts[0]["Sum"])

#     except Exception as e:
#         print(f"[aws_signals] throttle error: {e}")
#         return 0
    
# # ✅ SAME (working)
# def _permission_change() -> int:
#     IAM_EVENTS = {
#         "CreateRole", "DeleteRole", "AttachRolePolicy", "DetachRolePolicy",
#         "PutRolePolicy", "DeleteRolePolicy", "CreatePolicy", "DeletePolicy",
#     }
#     try:
#         ct = boto3.client("cloudtrail", region_name=REGION)

#         end = datetime.datetime.utcnow()
#         start = end - datetime.timedelta(minutes=15)

#         resp = ct.lookup_events(
#             LookupAttributes=[{"AttributeKey": "EventSource", "AttributeValue": "iam.amazonaws.com"}],
#             StartTime=start,
#             EndTime=end,
#             MaxResults=50,
#         )

#         for event in resp.get("Events", []):
#             if event.get("EventName") in IAM_EVENTS:
#                 return 1

#         return 0

#     except Exception as e:
#         print(f"[aws_signals] permission_change error: {e}")
#         return 0


# # ✅ SAME but slightly stronger detection
# def _dataset_public() -> int:
#     try:
#         s3 = boto3.client("s3", region_name=REGION)

#         acl = s3.get_bucket_acl(Bucket=S3_BUCKET)

#         for grant in acl.get("Grants", []):
#             uri = grant.get("Grantee", {}).get("URI", "")
#             if "AllUsers" in uri or "AuthenticatedUsers" in uri:
#                 return 1

#         # check public access block
#         try:
#             pab = s3.get_public_access_block(Bucket=S3_BUCKET)
#             cfg = pab.get("PublicAccessBlockConfiguration", {})

#             if not all([
#                 cfg.get("BlockPublicAcls", True),
#                 cfg.get("BlockPublicPolicy", True),
#                 cfg.get("IgnorePublicAcls", True),
#                 cfg.get("RestrictPublicBuckets", True)
#             ]):
#                 return 1
#         except Exception:
#             return 1

#         return 0

#     except Exception as e:
#         print(f"[aws_signals] dataset_public error: {e}")
#         return 0


# def _pipeline_execution_count() -> int:
#     try:
#         import pytz

#         cp = boto3.client("codepipeline", region_name=REGION)

#         resp = cp.list_pipeline_executions(
#             pipelineName=PIPELINE_NAME,
#             maxResults=100
#         )

#         cutoff = pytz.utc.localize(
#             datetime.datetime.utcnow() - datetime.timedelta(hours=24)
#         )

#         return sum(
#             1 for ex in resp.get("pipelineExecutionSummaries", [])
#             if ex.get("startTime", cutoff) >= cutoff
#         )

#     except Exception as e:
#         print(f"[aws_signals] pipeline_count error: {e}")
#         return 0


# def _abnormal_retraining() -> int:
#     return 1 if _pipeline_execution_count() > 5 else 0


# def _read_ml_signal(key: str, default: float) -> float:
#     import json

#     path = os.path.join(os.path.dirname(__file__), "ml_signals.json")

#     if not os.path.exists(path):
#         return default

#     try:
#         with open(path) as f:
#             return float(json.load(f).get(key, default))
#     except Exception:
#         return default

#5 claude wala 
"""
aws_signals.py — AWS CloudWatch / CloudTrail / S3 signal fetcher

Fixes applied:
  1. model_access_count now included in fetch_all_signals() return dict
     — was referenced in app.py but not returned from here
  2. _abnormal_retraining removed from return dict
     — it was derived from pipeline_count (redundant) and not in FEATURE_NAMES
  3. Return keys now exactly match FEATURE_NAMES in train_risk_gate.py
"""

import os
import boto3
import datetime
from dotenv import load_dotenv

load_dotenv()

REGION        = os.getenv("AWS_REGION",         "ap-southeast-2")
PIPELINE_NAME = os.getenv("CODEPIPELINE_NAME",  "secure-ml-pipeline")
S3_BUCKET     = os.getenv("S3_BUCKET",          "ml-dataset-bucket-demo-unique123")
LAMBDA_NAME   = os.getenv("LAMBDA_NAME",        "secure-ml-deploy")


def fetch_all_signals() -> dict:
    """
    Fetches all cloud/runtime signals from AWS.
    Return keys MUST match FEATURE_NAMES in train_risk_gate.py:
        dataset_public, permission_change, latency_spike,
        error_rate, throttle_count, model_access_count
    """
    return {
        "dataset_public":    _dataset_public(),
        "permission_change": _permission_change(),
        "latency_spike":     _latency_spike(),
        "error_rate":        _error_rate(),
        "throttle_count":    _throttle_count(),
        # FIX: model_access_count added — was missing from return dict
        # Referenced in app.py explanation logic and now in FEATURE_NAMES
        "model_access_count": _pipeline_execution_count(),
    }


def _latency_spike() -> float:
    """
    Lambda Duration (ms) normalised to 0-1.
    Formula: avg_duration_ms / 1000  (capped at 1.0 = 1 second+)
    Source: AWS/Lambda Duration metric via CloudWatch
    """
    try:
        cw  = boto3.client("cloudwatch", region_name=REGION)
        end = datetime.datetime.utcnow()
        start = end - datetime.timedelta(minutes=5)

        resp = cw.get_metric_statistics(
            Namespace="AWS/Lambda",
            MetricName="Duration",
            Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
            StartTime=start, EndTime=end,
            Period=300, Statistics=["Average"],
        )

        pts = resp.get("Datapoints", [])
        if not pts:
            return 0.0

        avg = sum(p["Average"] for p in pts) / len(pts)
        return round(min(avg / 1000.0, 1.0), 4)

    except Exception as e:
        print(f"[aws_signals] latency_spike error: {e}")
        return 0.0


def _error_rate() -> float:
    """
    Lambda Errors / Invocations over last 5 minutes.
    Returns float 0-1. >0.05 = elevated, >0.10 = critical (triggers block).
    Source: AWS/Lambda Errors + Invocations metrics via CloudWatch
    """
    try:
        cw  = boto3.client("cloudwatch", region_name=REGION)
        end = datetime.datetime.utcnow()
        start = end - datetime.timedelta(minutes=5)

        errors = cw.get_metric_statistics(
            Namespace="AWS/Lambda", MetricName="Errors",
            Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
            StartTime=start, EndTime=end,
            Period=300, Statistics=["Sum"],
        )
        invocations = cw.get_metric_statistics(
            Namespace="AWS/Lambda", MetricName="Invocations",
            Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
            StartTime=start, EndTime=end,
            Period=300, Statistics=["Sum"],
        )

        e = errors.get("Datapoints", [])
        i = invocations.get("Datapoints", [])

        if not e or not i:
            return 0.0

        # Avoid division by zero with max(..., 1)
        return round(min(e[0]["Sum"] / max(i[0]["Sum"], 1), 1.0), 4)

    except Exception as e:
        print(f"[aws_signals] error_rate error: {e}")
        return 0.0


def _throttle_count() -> int:
    """
    Lambda Throttles count over last 5 minutes (raw integer).
    >2 = elevated, >5 = critical (triggers block).
    Source: AWS/Lambda Throttles metric via CloudWatch
    """
    try:
        cw  = boto3.client("cloudwatch", region_name=REGION)
        end = datetime.datetime.utcnow()
        start = end - datetime.timedelta(minutes=5)

        resp = cw.get_metric_statistics(
            Namespace="AWS/Lambda", MetricName="Throttles",
            Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
            StartTime=start, EndTime=end,
            Period=300, Statistics=["Sum"],
        )

        pts = resp.get("Datapoints", [])
        return int(pts[0]["Sum"]) if pts else 0

    except Exception as e:
        print(f"[aws_signals] throttle_count error: {e}")
        return 0


def _permission_change() -> int:
    """
    Returns 1 if any IAM role/policy modification event occurred in last 15 minutes.
    Source: AWS CloudTrail — iam.amazonaws.com events
    MITRE ATT&CK TA0004: Privilege Escalation
    """
    IAM_EVENTS = {
        "CreateRole", "DeleteRole",
        "AttachRolePolicy", "DetachRolePolicy",
        "PutRolePolicy", "DeleteRolePolicy",
        "CreatePolicy", "DeletePolicy",
    }
    try:
        ct  = boto3.client("cloudtrail", region_name=REGION)
        end = datetime.datetime.utcnow()
        start = end - datetime.timedelta(minutes=15)

        resp = ct.lookup_events(
            LookupAttributes=[{
                "AttributeKey":   "EventSource",
                "AttributeValue": "iam.amazonaws.com"
            }],
            StartTime=start, EndTime=end,
            MaxResults=50,
        )

        for event in resp.get("Events", []):
            if event.get("EventName") in IAM_EVENTS:
                return 1
        return 0

    except Exception as e:
        print(f"[aws_signals] permission_change error: {e}")
        return 0


def _dataset_public() -> int:
    """
    Returns 1 if the training S3 bucket is publicly accessible.
    Checks both bucket ACL and Public Access Block configuration.
    MITRE ATT&CK T1530: Data from Cloud Storage Object
    """
    try:
        s3 = boto3.client("s3", region_name=REGION)

        # Check ACL grants
        acl = s3.get_bucket_acl(Bucket=S3_BUCKET)
        for grant in acl.get("Grants", []):
            uri = grant.get("Grantee", {}).get("URI", "")
            if "AllUsers" in uri or "AuthenticatedUsers" in uri:
                return 1

        # Check Public Access Block — all four must be True for bucket to be private
        try:
            pab = s3.get_public_access_block(Bucket=S3_BUCKET)
            cfg = pab.get("PublicAccessBlockConfiguration", {})
            if not all([
                cfg.get("BlockPublicAcls",       True),
                cfg.get("BlockPublicPolicy",      True),
                cfg.get("IgnorePublicAcls",       True),
                cfg.get("RestrictPublicBuckets",  True),
            ]):
                return 1
        except Exception:
            # If public access block config missing — bucket may be public
            return 1

        return 0

    except Exception as e:
        print(f"[aws_signals] dataset_public error: {e}")
        return 0


def _pipeline_execution_count() -> int:
    """
    Returns number of CodePipeline executions in last 24 hours.
    Used as model_access_count proxy.
    >100 = abnormal (possible model extraction / repeated adversarial queries)
    Source: AWS CodePipeline list_pipeline_executions
    """
    try:
        import pytz
        cp     = boto3.client("codepipeline", region_name=REGION)
        resp   = cp.list_pipeline_executions(
                     pipelineName=PIPELINE_NAME, maxResults=100)
        cutoff = pytz.utc.localize(
                     datetime.datetime.utcnow() - datetime.timedelta(hours=24))

        return sum(
            1 for ex in resp.get("pipelineExecutionSummaries", [])
            if ex.get("startTime", cutoff) >= cutoff
        )

    except Exception as e:
        print(f"[aws_signals] pipeline_count error: {e}")
        return 0


def _read_ml_signal(key: str, default: float) -> float:
    """Read ML signal from local JSON file (fallback mechanism)."""
    import json
    path = os.path.join(os.path.dirname(__file__), "ml_signals.json")
    if not os.path.exists(path):
        return default
    try:
        with open(path) as f:
            return float(json.load(f).get(key, default))
    except Exception:
        return default
