import os
from pathlib import Path

import yaml

POLICY_FILE = Path(__file__).resolve().parent / "policies.yaml"

ORDER = {"DEPLOY": 0, "MANUAL REVIEW": 1, "BLOCK": 2}
CANON = {"DEPLOY": "DEPLOY", "REVIEW": "MANUAL REVIEW",
         "MANUAL REVIEW": "MANUAL REVIEW", "BLOCK": "BLOCK",
         "BLOCKED_POLICY": "BLOCK"}
OPS = {
    "eq": lambda a, b: a == b,
    "ne": lambda a, b: a != b,
    "gt": lambda a, b: a > b,
    "lt": lambda a, b: a < b,
    "gte": lambda a, b: a >= b,
    "lte": lambda a, b: a <= b,
}
ENVS = ("dev", "staging", "prod")


def canon(action):
    """Unknown value mile to BLOCK (fail-closed)."""
    return CANON.get(str(action).upper(), "BLOCK")


def load_policies(path=POLICY_FILE):
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)["policies"]


def current_env(env=None):
    env = (env or os.getenv("DEPLOY_ENV", "prod")).lower()
    return env if env in ENVS else "prod"


def evaluate(facts, env=None, policies=None):
    env = current_env(env)
    policies = policies if policies is not None else load_policies()
    violations = []
    worst = "DEPLOY"
    for p in policies:
        value = facts.get(p["field"])
        if value is None:
            if p.get("on_missing") != "violate":
                continue
            hit, observed = True, "MISSING"
        else:
            try:
                hit = OPS[p["op"]](value, p["value"])
            except Exception:
                hit = True
            observed = value
        if hit:
            action = canon(p["action"].get(env, "BLOCK"))
            violations.append({"id": p["id"], "title": p["title"],
                               "action": action, "observed": observed,
                               "remediation": p.get("remediation", "")})
            if ORDER[action] > ORDER[worst]:
                worst = action
    return {"env": env, "action": worst, "violations": violations}


def decide(ml_decision, facts, env=None):
    """ML decision aur policy decision mein se jo SAKHT ho wahi final."""
    result = evaluate(facts, env)
    ml = canon(ml_decision)
    pol = result["action"]
    final = pol if ORDER[pol] > ORDER[ml] else ml
    if ORDER[pol] > ORDER[ml]:
        decided_by = "policy"
    elif pol == ml and pol != "DEPLOY":
        decided_by = "policy+ml"
    else:
        decided_by = "ml"
    if result["violations"]:
        summary = "; ".join(v["id"] + " " + v["title"] for v in result["violations"])
    else:
        summary = "Mandatory security checks passed. Decision based on ML risk assessment."
    return {"decision": final, "ml_decision": ml, "policy_action": pol,
            "decided_by": decided_by, "env": result["env"],
            "violations": result["violations"], "summary": summary}
