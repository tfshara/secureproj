from policy.engine import decide, evaluate
from supply_chain.checks import run_supply_chain_checks


def hybrid_assessment(signals, risk_function, env=None):

    # Collect actual supply chain security evidence
    supply = run_supply_chain_checks()

    # Combine existing cloud signals and security checks
    facts = {
        **signals,
        **supply
    }

    # Never use an unverified risk engine
    if supply.get("integrity_ok") is not True:
        policy_result = evaluate(facts, env)

        return {
            "risk_score": None,
            "ml_score": None,
            "baseline_decision": None,
            "decision": "BLOCK",
            "decided_by": "policy",
            "environment": policy_result["env"],
            "policy_action": "BLOCK",
            "policy_violations": policy_result["violations"],
            "supply_chain": supply,
            "explanation": [
                "Risk assessment blocked: artifact integrity verification failed."
            ]
        }

    # Incomplete live evidence does not go to XGBoost (whose features require
    # numerical measurements). Evaluate the actual security policy facts anyway.
    evidence = signals.get("aws_evidence")
    if evidence and evidence.get("status") != "ok":
        policy = evaluate(facts, env)
        failed = evidence["status"] == "unavailable"
        decision = "BLOCK" if failed or policy["action"] == "BLOCK" else "MANUAL REVIEW"
        reasons = [name + ": " + check.get("reason", check["status"])
                   for name, check in evidence["checks"].items()
                   if check["status"] != "ok"]
        summary = ("Required AWS evidence unavailable" if failed else
                   "No recent Lambda traffic; full risk assessment pending")
        if policy["violations"]:
            summary += "; " + "; ".join(v["id"] + " " + v["title"] for v in policy["violations"])
        return {
            "risk_score": None, "ml_score": None, "iso_score": None,
            "baseline_decision": None, "decision": decision,
            "decided_by": "evidence+policy", "environment": policy["env"],
            "policy_action": policy["action"], "policy_violations": policy["violations"],
            "policy_summary": summary, "supply_chain": supply,
            "assessment_status": "INCOMPLETE",
            "explanation": reasons + ["Security policies evaluated. Full ML risk score unavailable until runtime evidence is present. No automatic deployment."]
        }

    # Run existing risk assessment
    result = risk_function(signals)

    # Preserve the original assessment decision
    baseline_decision = result["decision"]

    # Evaluate security policies
    hybrid = decide(
        baseline_decision,
        facts,
        env
    )

    # Combine original and new assessment results
    return {
        **result,
        "baseline_decision": baseline_decision,
        "decision": hybrid["decision"],
        "policy_action": hybrid["policy_action"],
        "decided_by": hybrid["decided_by"],
        "environment": hybrid["env"],
        "policy_violations": hybrid["violations"],
        "policy_summary": hybrid["summary"],
        "supply_chain": supply
    }