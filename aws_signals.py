"""Read-only AWS evidence for the existing six risk-model features."""
import datetime as dt
import json
import math
import os

import boto3
from botocore.exceptions import ClientError
from botocore.config import Config
from dotenv import load_dotenv

load_dotenv()
REGION = os.getenv("AWS_REGION", "ap-southeast-2")
PIPELINE_NAME = os.getenv("CODEPIPELINE_NAME", "secure-ml-pipeline")
S3_BUCKET = os.getenv("S3_BUCKET", "ml-dataset-bucket-demo-unique123")
LAMBDA_NAME = os.getenv("LAMBDA_NAME", "secure-ml-deploy")
IAM_REGION = os.getenv("AWS_IAM_EVENT_REGION", "us-east-1")

# Keep the original feature time windows; allow a short delivery delay for CloudWatch.
CW_DELAY_MINUTES = 2
CONFIG = Config(connect_timeout=3, read_timeout=5, retries={"total_max_attempts": 2})

class AwsEvidenceUnavailable(Exception):
    """A required AWS signal could not be observed."""
    def __init__(self, evidence):
        self.evidence = evidence
        errors = [f"{name}: {check['reason']}" for name, check in
                  evidence["checks"].items() if check["status"] != "ok"]
        super().__init__("AWS evidence unavailable — " + "; ".join(errors))


class NoRecordedInvocations(Exception):
    def __init__(self, evidence, signals):
        self.evidence = evidence
        self.signals = signals


def _client(service, region=REGION):
    return boto3.client(service, region_name=region, config=CONFIG)


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _code(exc):
    if isinstance(exc, ClientError):
        return str(exc.response.get("Error", {}).get("Code", "ClientError"))
    if isinstance(exc, ValueError):
        return str(exc)
    return type(exc).__name__


def _count_points(points):
    total = sum(float(p["Sum"]) for p in points)
    if not math.isfinite(total) or total < 0 or not total.is_integer():
        raise ValueError("invalid CloudWatch count")
    return int(total)


def _runtime(now):
    cw = _client("cloudwatch")
    end = (now - dt.timedelta(minutes=CW_DELAY_MINUTES)).replace(second=0, microsecond=0)
    start = end - dt.timedelta(minutes=5)

    def query(metric, statistics):
        return cw.get_metric_statistics(
            Namespace="AWS/Lambda", MetricName=metric,
            Dimensions=[{"Name": "FunctionName", "Value": LAMBDA_NAME}],
            StartTime=start, EndTime=end, Period=60, Statistics=statistics,
        )["Datapoints"]

    invocations = _count_points(query("Invocations", ["Sum"]))
    if invocations == 0:
        # A successful query with no recorded calls is not a failed AWS connection.
        # Errors / Invocations is undefined; there is no meaningful average duration.
        throttle_points = query("Throttles", ["Sum"])
        throttles = _count_points(throttle_points) if throttle_points else None
        raise NoRecordedInvocations({
            "source": "CloudWatch AWS/Lambda",
            "function": LAMBDA_NAME, "region": REGION,
            "window_start": start.isoformat(), "window_end": end.isoformat(),
            "invocations": 0, "errors": None, "throttles": throttles,
            "avg_duration_ms": None,
            "reason": "No recorded Lambda invocations in this window",
            "note": "Function may be idle or metrics may not yet have arrived. Runtime error rate and duration are not assessed."
        }, {"latency_spike": None, "error_rate": None, "throttle_count": throttles})
    duration = query("Duration", ["Average", "SampleCount"])
    samples = sum(float(p["SampleCount"]) for p in duration)
    if samples <= 0:
        raise ValueError("no Lambda Duration samples for this window")
    avg_ms = sum(float(p["Average"]) * float(p["SampleCount"]) for p in duration) / samples
    if not math.isfinite(avg_ms) or avg_ms < 0:
        raise ValueError("invalid Lambda Duration")
    err_points = query("Errors", ["Sum"])
    throttle_points = query("Throttles", ["Sum"])
    errors = _count_points(err_points)
    throttles = _count_points(throttle_points)
    if errors > invocations:
        raise ValueError("Lambda Errors exceed Invocations; metrics may still be arriving")

    return {
        "latency_spike": round(min(avg_ms / 1000.0, 1.0), 4),
        "error_rate": round(errors / invocations, 4),
        "throttle_count": throttles,
    }, {
        "source": "CloudWatch AWS/Lambda",
        "function": LAMBDA_NAME,
        "region": REGION,
        "window_start": start.isoformat(),
        "window_end": end.isoformat(),
        "invocations": invocations,
        "errors": errors,
        "throttles": throttles,
        "duration_samples": samples,
        "avg_duration_ms": round(avg_ms, 3),
        "empty_count_metrics": [name for name, points in
                                (("Errors", err_points), ("Throttles", throttle_points))
                                if not points],
        "note": "Empty error/throttle series are treated as no reported events only after successful queries with recorded invocation and duration data. Duration feature is normalized latency, not a measured change versus a latency baseline."
    }


def _dataset(now):
    s3 = _client("s3")
    acl = s3.get_bucket_acl(Bucket=S3_BUCKET)
    public_acl = any(
        g.get("Grantee", {}).get("URI", "").endswith(("/AllUsers", "/AuthenticatedUsers"))
        for g in acl["Grants"]
    )
    try:
        public_policy = s3.get_bucket_policy_status(Bucket=S3_BUCKET)["PolicyStatus"]["IsPublic"]
        if not isinstance(public_policy, bool):
            raise ValueError("invalid bucket policy status")
    except ClientError as exc:
        if _code(exc) != "NoSuchBucketPolicy":
            raise
        public_policy = False
    try:
        pab = s3.get_public_access_block(Bucket=S3_BUCKET)["PublicAccessBlockConfiguration"]
    except ClientError as exc:
        if _code(exc) != "NoSuchPublicAccessBlockConfiguration":
            raise
        pab = {}
    flags = ("BlockPublicAcls", "IgnorePublicAcls", "BlockPublicPolicy", "RestrictPublicBuckets")
    incomplete = [flag for flag in flags if pab.get(flag) is not True]
    return {"dataset_public": int(public_acl or public_policy or bool(incomplete))}, {
        "source": "S3 bucket ACL, policy status and public access block",
        "bucket": S3_BUCKET,
        "public_acl_grant": public_acl,
        "public_policy": public_policy,
        "missing_or_disabled_bucket_protections": incomplete,
        "note": "Conservative risk flag, not proof of effective public access. Account-level settings and object-level policies are not evaluated."
    }


IAM_EVENTS = {
    "CreateRole", "DeleteRole", "AttachRolePolicy", "DetachRolePolicy",
    "PutRolePolicy", "DeleteRolePolicy", "CreatePolicy", "DeletePolicy",
    "CreatePolicyVersion", "SetDefaultPolicyVersion", "UpdateAssumeRolePolicy",
    "AttachUserPolicy", "DetachUserPolicy", "PutUserPolicy", "DeleteUserPolicy",
    "AttachGroupPolicy", "DetachGroupPolicy", "PutGroupPolicy", "DeleteGroupPolicy",
    "AddUserToGroup", "RemoveUserFromGroup", "PutRolePermissionsBoundary",
    "DeleteRolePermissionsBoundary", "PutUserPermissionsBoundary",
    "DeleteUserPermissionsBoundary",
}


def _iam(now):
    ct = _client("cloudtrail", IAM_REGION)
    args = dict(LookupAttributes=[{"AttributeKey": "EventSource", "AttributeValue": "iam.amazonaws.com"}],
                StartTime=now - dt.timedelta(minutes=15), EndTime=now, MaxResults=50)
    names = set()
    pages = 0
    while True:
        page = ct.lookup_events(**args)
        pages += 1
        for event in page["Events"]:
            name = event.get("EventName")
            if name in IAM_EVENTS:
                raw = json.loads(event.get("CloudTrailEvent", "{}"))
                if not raw.get("errorCode"):
                    names.add(name)
        token = page.get("NextToken")
        if not token:
            break
        args["NextToken"] = token
        if pages >= 20:
            raise ValueError("IAM history pagination limit reached; evidence incomplete")
    return {"permission_change": int(bool(names))}, {
        "source": "CloudTrail IAM management event history",
        "region": IAM_REGION,
        "window_minutes": 15,
        "matched_event_names": sorted(names),
        "pages_read": pages,
        "note": "Selected IAM changes only; CloudTrail delivery may be delayed. A change is not proof of compromise."
    }


def _pipeline(now):
    cp = _client("codepipeline")
    cutoff = now - dt.timedelta(hours=24)
    count = 0
    pages = 0
    args = {"pipelineName": PIPELINE_NAME, "maxResults": 100}
    while True:
        page = cp.list_pipeline_executions(**args)
        pages += 1
        executions = page["pipelineExecutionSummaries"]
        count += sum(cutoff <= ex["startTime"] <= now for ex in executions)
        token = page.get("nextToken")
        if not token or (executions and all(ex["startTime"] < cutoff for ex in executions)):
            break
        args["nextToken"] = token
        if pages >= 20:
            raise ValueError("CodePipeline pagination limit reached; evidence incomplete")
    return {"model_access_count": count}, {
        "source": "CodePipeline execution history",
        "pipeline": PIPELINE_NAME,
        "window_hours": 24,
        "execution_count": count,
        "pages_read": pages,
        "note": "Legacy model_access_count feature is a pipeline-activity proxy, not an inference or model-access count."
    }


def _collect(checks, require_complete=False):
    now = _now()
    evidence = {"source": "aws_api", "collected_utc": now.isoformat(), "checks": {}}
    signals = {}
    for name, fn in checks:
        try:
            values, details = fn(now)
            signals.update(values)
            evidence["checks"][name] = {"status": "ok", **details}
        except NoRecordedInvocations as exc:
            signals.update(exc.signals)
            evidence["checks"][name] = {"status": "no_traffic", **exc.evidence}
        except Exception as exc:
            evidence["checks"][name] = {"status": "unavailable", "reason": _code(exc)}
    states = [c["status"] for c in evidence["checks"].values()]
    evidence["status"] = ("unavailable" if "unavailable" in states else
                          "partial" if "no_traffic" in states else "ok")
    if require_complete and evidence["status"] != "ok":
        raise AwsEvidenceUnavailable(evidence)
    # Keep collected signals; explicitly mark missing fields, never substitute zeros.
    keys = {"s3": ("dataset_public",), "cloudtrail": ("permission_change",),
            "cloudwatch": ("latency_spike", "error_rate", "throttle_count"),
            "codepipeline": ("model_access_count",)}
    for name, _ in checks:
        for key in keys[name]:
            signals.setdefault(key, None)
    return {**signals, "aws_evidence": evidence}


def fetch_runtime_signals():
    return _collect([("cloudwatch", _runtime)], require_complete=True)


def fetch_all_signals():
    return _collect([("s3", _dataset), ("cloudtrail", _iam),
                     ("cloudwatch", _runtime), ("codepipeline", _pipeline)])


if __name__ == "__main__":
    try:
        print(json.dumps(fetch_all_signals(), indent=2))
    except AwsEvidenceUnavailable as exc:
        print(json.dumps({"status": "unavailable", "message": str(exc),
                          "aws_evidence": exc.evidence}, indent=2))
        raise SystemExit(2)
