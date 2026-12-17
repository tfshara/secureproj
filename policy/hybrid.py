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