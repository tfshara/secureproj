import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from governance import approvals

rid = approvals.request_review("risk_model.pkl", 0.44,
                               "DEMO: SEC-006 Model provenance unavailable",
                               requested_by="pipeline")
print("created demo approval request", rid)
