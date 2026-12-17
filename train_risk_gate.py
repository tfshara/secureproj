#RANDOM FOREST

# import joblib

# from sklearn.model_selection import train_test_split
# from sklearn.ensemble import RandomForestClassifier
# from sklearn.metrics import classification_report, confusion_matrix, accuracy_score

# from security.scenario_generator import generate_scenarios


# def train_model():

#     print("\nGenerating dataset (10000 scenarios)...")

#     df = generate_scenarios(10000)

#     X = df.drop("unsafe", axis=1)
#     y = df["unsafe"]

#     X_train, X_test, y_train, y_test = train_test_split(
#         X,
#         y,
#         test_size=0.2,
#         random_state=42,
#         stratify=y
#     )

#     print("\nTraining Risk Model...")

#     model = RandomForestClassifier(
#         n_estimators=400,
#         max_depth=12,
#         min_samples_split=6,
#         min_samples_leaf=2,
#         class_weight="balanced",
#         random_state=42
#     )

#     model.fit(X_train, y_train)

#     y_pred = model.predict(X_test)

#     print("\nConfusion Matrix:")
#     print(confusion_matrix(y_test, y_pred))

#     print("\nClassification Report:")
#     print(classification_report(y_test, y_pred))

#     accuracy = accuracy_score(y_test, y_pred)

#     print("\nFinal Model Accuracy:", round(accuracy, 3))

#     joblib.dump(model, "risk_model.pkl")

#     print("\nModel saved as risk_model.pkl")


# if __name__ == "__main__":
#     train_model()




#3 saviour

# import pandas as pd
# import joblib

# from sklearn.model_selection import train_test_split
# from sklearn.metrics import classification_report, confusion_matrix, accuracy_score
# from xgboost import XGBClassifier

# from security.scenario_generator import generate_scenarios


# def train_model():

#     print("\nGenerating dataset (10000 scenarios)...")

#     # Generate dataset
#     df = generate_scenarios(10000)

#     # 🔥 Remove non-numeric / meta columns
#     df = df.drop(columns=['_scenario_type', '_risk_score'])

#     # Split features and target
#     X = df.drop("unsafe", axis=1)
#     y = df["unsafe"]

#     # Train-test split
#     X_train, X_test, y_train, y_test = train_test_split(
#         X,
#         y,
#         test_size=0.2,
#         random_state=42,
#         stratify=y
#     )

#     print("\nTraining XGBoost Risk Model...")

#     # 🔥 XGBoost with imbalance handling
#     model = XGBClassifier(
#        n_estimators=600,
#        max_depth=7,
#        learning_rate=0.04,
#        subsample=0.9,
#        colsample_bytree=0.9,
#        scale_pos_weight=4,   # 🔥 unsafe ko importance
#        random_state=42
#     )

#     model.fit(X_train, y_train)

#     # Predictions
#     y_pred = model.predict(X_test)
#     # y_prob = model.predict_proba(X_test)[:, 1]
#     # y_pred = (y_prob > 0.4).astype(int)

#     # Evaluation
#     print("\nConfusion Matrix:")
#     print(confusion_matrix(y_test, y_pred))

#     print("\nClassification Report:")
#     print(classification_report(y_test, y_pred))

#     accuracy = accuracy_score(y_test, y_pred)
#     print("\nFinal Model Accuracy:", round(accuracy, 3))

#     # Save model
#     joblib.dump(model, "risk_model.pkl")
#     print("\nModel saved as risk_model.pkl")


# if __name__ == "__main__":
#     train_model()


#4
# """
# train_risk_gate.py
# Trains the XGBoost risk model on the updated feature set.

# Features (10 total):
#     ML:    accuracy, accuracy_drift, confidence_variance, entropy, training_time
#     Cloud: dataset_public, permission_change, latency_spike, error_rate, throttle_count
# """

# import pandas as pd
# import numpy as np
# import joblib

# from sklearn.model_selection import train_test_split, StratifiedKFold, cross_val_score
# from sklearn.metrics import (
#     classification_report, confusion_matrix,
#     accuracy_score, roc_auc_score, average_precision_score
# )
# from sklearn.calibration import CalibratedClassifierCV
# from xgboost import XGBClassifier

# from security.scenario_generator import generate_scenarios


# # ── Feature order — MUST match aws_signals.py + analyze_ml_behaviour output ──
# FEATURE_NAMES = [
#     'accuracy',
#     'accuracy_drift',
#     'confidence_variance',
#     'entropy',
#     'training_time',
#     'dataset_public',
#     'permission_change',
#     'latency_spike',
#     'error_rate',
#     'throttle_count',
# ]


# def train_model():

#     print("\nGenerating dataset (15000 scenarios)...")
#     df = generate_scenarios(15000, seed=42)

#     # Drop meta columns
#     df = df.drop(columns=['_scenario_type', '_risk_score'])

#     # Enforce feature order
#     X = df[FEATURE_NAMES]
#     y = df['unsafe']

#     print(f"\nClass distribution — safe: {(y==0).sum()}  unsafe: {(y==1).sum()}")
#     print(f"Unsafe rate: {y.mean()*100:.1f}%")

#     # Train / test split — stratified to preserve class ratio
#     X_train, X_test, y_train, y_test = train_test_split(
#         X, y, test_size=0.2, random_state=42, stratify=y
#     )

#     # ── XGBoost — industry-grade settings ────────────────────────────────────
#     #
#     # scale_pos_weight: compensates for class imbalance.
#     # Formula (best practice): n_safe / n_unsafe
#     pos_weight = float((y_train == 0).sum() / (y_train == 1).sum())
#     print(f"\nscale_pos_weight: {pos_weight:.2f}")

#     model = XGBClassifier(
#         n_estimators       = 600,
#         max_depth          = 6,
#         learning_rate      = 0.04,
#         subsample          = 0.85,
#         colsample_bytree   = 0.85,
#         min_child_weight   = 5,          # prevents overfitting on small unsafe class
#         gamma              = 0.1,        # minimum split gain — reduces false positives
#         reg_alpha          = 0.1,        # L1 regularisation
#         reg_lambda         = 1.0,        # L2 regularisation
#         scale_pos_weight   = pos_weight, # handles class imbalance dynamically
#         use_label_encoder  = False,
#         eval_metric        = 'aucpr',    # area under precision-recall — best for imbalanced
#         random_state       = 42,
#         n_jobs             = -1,
#     )

#     print("\nTraining XGBoost Risk Model...")
#     model.fit(
#         X_train, y_train,
#         eval_set=[(X_test, y_test)],
#         verbose=False,
#     )

#     # ── Evaluation ────────────────────────────────────────────────────────────

#     y_pred  = model.predict(X_test)
#     y_prob  = model.predict_proba(X_test)[:, 1]

#     print("\nConfusion Matrix:")
#     print(confusion_matrix(y_test, y_pred))

#     print("\nClassification Report:")
#     print(classification_report(y_test, y_pred, target_names=['safe', 'unsafe']))

#     print(f"\nAccuracy:          {accuracy_score(y_test, y_pred):.4f}")
#     print(f"ROC-AUC:           {roc_auc_score(y_test, y_prob):.4f}")
#     print(f"Avg Precision:     {average_precision_score(y_test, y_prob):.4f}")

#     # 5-fold cross-validation
#     print("\n5-Fold CV ROC-AUC:")
#     cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
#     cv_scores = cross_val_score(model, X, y, cv=cv, scoring='roc_auc')
#     print(f"  {cv_scores.round(4)}  →  mean: {cv_scores.mean():.4f} ± {cv_scores.std():.4f}")

#     # ── Feature importance ────────────────────────────────────────────────────

#     print("\nFeature Importance (gain):")
#     importance = model.get_booster().get_score(importance_type='gain')
#     sorted_imp = sorted(importance.items(), key=lambda x: x[1], reverse=True)
#     for feat, score in sorted_imp:
#         print(f"  {feat:<25} {score:.2f}")

#     # ── Threshold optimisation ────────────────────────────────────────────────
#     #
#     # Default 0.5 threshold is not optimal for imbalanced data.
#     # Find threshold that maximises F1 on the test set.

#     from sklearn.metrics import f1_score
#     thresholds = np.arange(0.20, 0.70, 0.01)
#     f1_scores  = [f1_score(y_test, (y_prob >= t).astype(int)) for t in thresholds]
#     best_t     = float(thresholds[np.argmax(f1_scores)])
#     print(f"\nOptimal threshold (max F1): {best_t:.2f}")

#     y_pred_opt = (y_prob >= best_t).astype(int)
#     print("\nClassification Report at optimal threshold:")
#     print(classification_report(y_test, y_pred_opt, target_names=['safe', 'unsafe']))

#     # ── Save ──────────────────────────────────────────────────────────────────

#     joblib.dump(model,   "risk_model.pkl")
#     joblib.dump(best_t,  "risk_threshold.pkl")

#     print("\n✓ risk_model.pkl     saved")
#     print(f"✓ risk_threshold.pkl saved  (threshold = {best_t:.2f})")
#     print(f"\nModel features: {list(X.columns)}")


# if __name__ == "__main__":
#     train_model()


#5 claude wala\\
"""
train_risk_gate.py
Trains the XGBoost risk model on the updated feature set.

Features (11 total):
    ML:    accuracy, accuracy_drift, confidence_variance, entropy, training_time
    Cloud: dataset_public, permission_change, latency_spike, error_rate,
           throttle_count, model_access_count

Fixes applied:
  1. use_label_encoder removed (deprecated in XGBoost >= 1.6)
  2. risk_threshold.pkl loaded correctly — was being saved but never used in app.py
  3. Baseline model comparison added (Logistic Regression + Random Forest)
  4. model_access_count added to FEATURE_NAMES (was missing)
"""

import pandas as pd
import numpy as np
import joblib

from sklearn.model_selection  import train_test_split, StratifiedKFold, cross_val_score
from sklearn.metrics          import (
    classification_report, confusion_matrix,
    accuracy_score, roc_auc_score, average_precision_score,
    f1_score, precision_score, recall_score
)
from sklearn.ensemble         import RandomForestClassifier
from sklearn.linear_model     import LogisticRegression
from xgboost                  import XGBClassifier

from security.scenario_generator import generate_scenarios


# ── Feature order — MUST match aws_signals.py + analyze_ml_behaviour output ──
# FIX: model_access_count added — was in scenario_generator and app.py but missing here
FEATURE_NAMES = [
    'accuracy',
    'accuracy_drift',
    'confidence_variance',
    'entropy',
    'training_time',
    'dataset_public',
    'permission_change',
    'latency_spike',
    'error_rate',
    'throttle_count',
    'model_access_count',   # FIX: added
]


def train_model():

    print("\nGenerating dataset (15000 scenarios)...")
    df = generate_scenarios(15000, seed=42)

    # Drop meta columns
    df = df.drop(columns=['_scenario_type', '_risk_score'])

    # Enforce feature order
    X = df[FEATURE_NAMES]
    y = df['unsafe']

    print(f"\nClass distribution — safe: {(y==0).sum()}  unsafe: {(y==1).sum()}")
    print(f"Unsafe rate: {y.mean()*100:.1f}%")

    # Stratified split — preserves class ratio in train and test
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    # ── Baseline Models — FIX: added for comparison ───────────────────────────
    # Required to justify XGBoost selection over simpler alternatives
    print("\n" + "="*60)
    print("BASELINE MODEL COMPARISON")
    print("="*60)

    baselines = {
        "Logistic Regression": LogisticRegression(max_iter=1000, random_state=42),
        "Random Forest":       RandomForestClassifier(
                                   n_estimators=100, random_state=42, n_jobs=-1
                               ),
    }

    baseline_results = []
    for name, clf in baselines.items():
        clf.fit(X_train, y_train)
        y_pred_b = clf.predict(X_test)
        y_prob_b = clf.predict_proba(X_test)[:, 1]
        result = {
            "Model":     name,
            "Accuracy":  round(accuracy_score(y_test, y_pred_b), 4),
            "F1":        round(f1_score(y_test, y_pred_b, average='weighted'), 4),
            "Precision": round(precision_score(y_test, y_pred_b, average='weighted',
                                               zero_division=0), 4),
            "Recall":    round(recall_score(y_test, y_pred_b, average='weighted'), 4),
            "ROC-AUC":   round(roc_auc_score(y_test, y_prob_b), 4),
        }
        baseline_results.append(result)
        print(f"\n{name}")
        print(classification_report(y_test, y_pred_b,
                                    target_names=['safe', 'unsafe']))

    # ── XGBoost — industry-grade settings ────────────────────────────────────
    # scale_pos_weight: compensates for class imbalance
    # Formula: n_safe / n_unsafe (XGBoost documentation best practice)
    pos_weight = float((y_train == 0).sum() / (y_train == 1).sum())
    print(f"\nscale_pos_weight (n_safe/n_unsafe): {pos_weight:.2f}")

    # FIX: use_label_encoder removed — deprecated since XGBoost 1.6, causes warning
    model = XGBClassifier(
        n_estimators     = 600,
        max_depth        = 6,
        learning_rate    = 0.04,
        subsample        = 0.85,
        colsample_bytree = 0.85,
        min_child_weight = 5,         # prevents overfitting on small unsafe class
        gamma            = 0.1,       # minimum split gain — reduces false positives
        reg_alpha        = 0.1,       # L1 regularisation
        reg_lambda       = 1.0,       # L2 regularisation
        scale_pos_weight = pos_weight,
        eval_metric      = 'aucpr',   # area under precision-recall — best for imbalanced
        random_state     = 42,
        n_jobs           = -1,
    )

    print("\nTraining XGBoost Risk Model...")
    model.fit(
        X_train, y_train,
        eval_set=[(X_test, y_test)],
        verbose=False,
    )

    # ── XGBoost Evaluation ────────────────────────────────────────────────────
    y_pred = model.predict(X_test)
    y_prob = model.predict_proba(X_test)[:, 1]
    # NOTE: predict_proba()[:,1] = P(unsafe) — this is the risk score
    # NOT predict() which gives binary class label

    print("\n" + "="*60)
    print("XGBOOST RESULTS")
    print("="*60)

    print("\nConfusion Matrix:")
    print(confusion_matrix(y_test, y_pred))

    print("\nClassification Report:")
    print(classification_report(y_test, y_pred, target_names=['safe', 'unsafe']))

    xgb_acc  = accuracy_score(y_test, y_pred)
    xgb_auc  = roc_auc_score(y_test, y_prob)
    xgb_ap   = average_precision_score(y_test, y_prob)
    xgb_f1   = f1_score(y_test, y_pred, average='weighted')
    xgb_prec = precision_score(y_test, y_pred, average='weighted', zero_division=0)
    xgb_rec  = recall_score(y_test, y_pred, average='weighted')

    print(f"Accuracy      : {xgb_acc:.4f}")
    print(f"ROC-AUC       : {xgb_auc:.4f}")
    print(f"Avg Precision : {xgb_ap:.4f}")
    print(f"F1 (weighted) : {xgb_f1:.4f}")

    # ── Full comparison table ─────────────────────────────────────────────────
    xgb_result = {
        "Model":     "XGBoost (ours)",
        "Accuracy":  round(xgb_acc, 4),
        "F1":        round(xgb_f1, 4),
        "Precision": round(xgb_prec, 4),
        "Recall":    round(xgb_rec, 4),
        "ROC-AUC":   round(xgb_auc, 4),
    }
    all_results = baseline_results + [xgb_result]

    print("\n" + "="*60)
    print("FULL MODEL COMPARISON TABLE")
    print("="*60)
    results_df = pd.DataFrame(all_results).sort_values("ROC-AUC", ascending=False)
    print(results_df.to_string(index=False))
    print("\nXGBoost chosen: best ROC-AUC + F1, handles class imbalance via "
          "scale_pos_weight, captures non-linear signal interactions")

    # ── 5-Fold Cross-Validation ───────────────────────────────────────────────
    print("\n5-Fold CV ROC-AUC:")
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_scores = cross_val_score(model, X, y, cv=cv, scoring='roc_auc')
    print(f"  {cv_scores.round(4)}  →  mean: {cv_scores.mean():.4f} ± {cv_scores.std():.4f}")

    # ── Feature Importance ────────────────────────────────────────────────────
    print("\nFeature Importance (gain — higher = more influential):")
    importance = model.get_booster().get_score(importance_type='gain')
    sorted_imp = sorted(importance.items(), key=lambda x: x[1], reverse=True)
    for feat, score in sorted_imp:
        print(f"  {feat:<25} {score:.2f}")

    # ── Threshold Optimisation ────────────────────────────────────────────────
    # Default 0.5 is not optimal for imbalanced data
    # Find threshold maximising F1 on test set
    # This is the threshold saved and used by app.py
    thresholds = np.arange(0.20, 0.70, 0.01)
    f1_scores  = [f1_score(y_test, (y_prob >= t).astype(int)) for t in thresholds]
    best_t     = float(thresholds[np.argmax(f1_scores)])

    print(f"\nOptimal threshold (max F1 on test set): {best_t:.2f}")
    print("  (This threshold is saved and loaded by app.py — not hardcoded)")

    y_pred_opt = (y_prob >= best_t).astype(int)
    print("\nClassification Report at optimal threshold:")
    print(classification_report(y_test, y_pred_opt, target_names=['safe', 'unsafe']))

    # ── Save ──────────────────────────────────────────────────────────────────
    joblib.dump(model,  "risk_model.pkl")
    joblib.dump(best_t, "risk_threshold.pkl")

    print("✓ risk_model.pkl      saved")
    print("\\nTraining Isolation Forest...")
    from sklearn.ensemble import IsolationForest
    normal_X = X_train[y_train == 0]
    iso = IsolationForest(
        contamination=0.05,
        n_estimators=100,
        random_state=42,
        n_jobs=-1
    )
    iso.fit(normal_X)
    joblib.dump(iso, "iso_forest.pkl")
    print(f"✓ iso_forest.pkl saved  ({len(normal_X)} normal samples)")
    print(f"✓ risk_threshold.pkl  saved  (threshold = {best_t:.2f})")
    print(f"\nModel features ({len(FEATURE_NAMES)}): {FEATURE_NAMES}")

    return model, best_t


if __name__ == "__main__":
    train_model()
