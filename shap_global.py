import shap
import joblib
import pandas as pd

# Load trained model
# --- Supply-chain integrity gate: verify signed artifacts BEFORE any model loads ---
from supply_chain.gate import enforce_integrity
enforce_integrity()
model = joblib.load("risk_model.pkl")

# Feature names (same as app.py)
features = [
    'accuracy', 'accuracy_drift', 'confidence_variance', 'entropy',
    'training_time', 'dataset_public', 'permission_change',
    'latency_spike', 'error_rate', 'throttle_count', 'model_access_count'
]

# IMPORTANT: generate data same way as training
from security.scenario_generator import generate_scenarios

df = generate_scenarios(n=2000, seed=42)

X = df[features]

# Create SHAP explainer
explainer = shap.TreeExplainer(model)

# Compute SHAP values
shap_values = explainer.shap_values(X)

# Plot (THIS is your thesis figure)
shap.summary_plot(shap_values, X)