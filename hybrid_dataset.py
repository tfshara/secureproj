# """
# hybrid_dataset.py
# =================
# Builds a hybrid training dataset for SecureProj risk engine.

# Split:
#   70%  Real  → CICIDS2017 CSV files  (network/system attack signals)
#   30%  Synth → Research-based distributions (ML deployment signals)

# Real features  : cpu_spike, network_anomaly, permission_change, dataset_public
# Synth features : accuracy_drift, entropy, confidence_variance, training_time
# Label          : unsafe  (1 = risky/attack, 0 = benign)
# """

# import os
# import glob
# import numpy as np
# import pandas as pd
# from pathlib import Path

# # ── Paths ──────────────────────────────────────────────────────────────────────
# CICIDS_DIR = Path("cicids_raw")          # folder created by unzip
# OUTPUT_PATH = Path("data") / "hybrid_dataset.csv"
# OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

# RANDOM_SEED = 42
# rng = np.random.default_rng(RANDOM_SEED)

# # ──────────────────────────────────────────────────────────────────────────────
# # PART 1 — REAL DATA  (70%)
# # CICIDS2017 column names have leading/trailing spaces → strip them
# # ──────────────────────────────────────────────────────────────────────────────

# # CICIDS2017 columns we care about (stripped names)
# CICIDS_FEATURE_MAP = {
#     # CICIDS column            →  our feature name
#     "Total Fwd Packets"        : "network_anomaly",   # high pkt count = anomaly
#     "Total Backward Packets"   : "network_anomaly_b", # helper, dropped after merge
#     "Flow Bytes/s"             : "cpu_spike",          # high throughput ~ CPU load
#     "Flow Duration"            : "training_time",      # reused as flow duration signal
#     "Label"                    : "cicids_label",
# }

# ATTACK_LABELS = {            # CICIDS2017 labels → unsafe=1
#     "BENIGN"  : 0,
#     "DoS Hulk": 1, "DoS GoldenEye": 1, "DoS slowloris": 1, "DoS Slowhttptest": 1,
#     "DDoS"    : 1,
#     "PortScan": 1,
#     "Bot"     : 1,
#     "Infiltration": 1,
#     "Web Attack – Brute Force": 1,
#     "Web Attack – XSS": 1,
#     "Web Attack – Sql Injection": 1,
#     "FTP-Patator": 1, "SSH-Patator": 1,
#     "Heartbleed": 1,
# }


# def load_cicids(cicids_dir: Path, sample_frac: float = 0.15) -> pd.DataFrame:
#     """
#     Load all CICIDS2017 CSVs, keep relevant columns, normalise, sample.
#     sample_frac per file to keep memory reasonable (7 files × ~700k rows each).
#     """
#     csv_files = sorted(glob.glob(str(cicids_dir / "*.csv")))
#     if not csv_files:
#         raise FileNotFoundError(
#             f"No CSV files found in '{cicids_dir}'. "
#             "Run:  kaggle datasets download -d chethuhn/network-intrusion-dataset -p cicids_raw"
#         )

#     frames = []
#     for fp in csv_files:
#         print(f"  Loading {Path(fp).name} …")
#         df = pd.read_csv(fp, low_memory=False)
#         df.columns = df.columns.str.strip()          # remove whitespace from headers

#         # Keep only columns we need (flexible — use what's available)
#         needed = ["Total Fwd Packets", "Total Backward Packets",
#                   "Flow Bytes/s", "Flow Duration", "Label"]
#         available = [c for c in needed if c in df.columns]
#         df = df[available].copy()

#         # Sample to reduce size
#         df = df.sample(frac=sample_frac, random_state=RANDOM_SEED)
#         frames.append(df)

#     raw = pd.concat(frames, ignore_index=True)
#     print(f"  CICIDS raw rows loaded: {len(raw):,}")
#     return raw


# def engineer_cicids_features(raw: pd.DataFrame) -> pd.DataFrame:
#     """
#     Map CICIDS columns → SecureProj features.
#     ⚠️  NO feature may be derived from the Label column — only from raw network stats.
#     Label is used ONLY at the very end to set df["unsafe"].
#     """
#     df = pd.DataFrame()
#     n = len(raw)

#     # ── Raw numeric columns (label-blind) ─────────────────────────────────────
#     fwd = pd.to_numeric(
#         raw.get("Total Fwd Packets", pd.Series(0, index=raw.index)),
#         errors="coerce").fillna(0).clip(lower=0)

#     bwd = pd.to_numeric(
#         raw.get("Total Backward Packets", pd.Series(0, index=raw.index)),
#         errors="coerce").fillna(0).clip(lower=0)

#     flow_bps = pd.to_numeric(
#         raw.get("Flow Bytes/s", pd.Series(0, index=raw.index)),
#         errors="coerce").fillna(0).clip(lower=0)

#     flow_dur = pd.to_numeric(
#         raw.get("Flow Duration", pd.Series(1, index=raw.index)),
#         errors="coerce").fillna(1).clip(lower=1)

#     total_pkts = fwd + bwd

#     # ── Feature 1: network_anomaly — high packet count → anomaly ──────────────
#     df["network_anomaly"] = (total_pkts > total_pkts.quantile(0.75)).astype(int)

#     # ── Feature 2: cpu_spike — high throughput → CPU stress ───────────────────
#     df["cpu_spike"] = (flow_bps > flow_bps.quantile(0.80)).astype(int)

#     # ── Feature 3: permission_change — short bursty flows suggest auth attempts
#     # Short duration AND high fwd packets = suspicious burst (no label used)
#     dur_low   = flow_dur < flow_dur.quantile(0.30)
#     pkts_high = fwd > fwd.quantile(0.70)
#     df["permission_change"] = (dur_low & pkts_high).astype(int)

#     # ── Feature 4: dataset_public — low bytes/s long flows = open/idle streams
#     # High duration + low bytes/s → likely benign open connection
#     dur_high  = flow_dur > flow_dur.quantile(0.60)
#     bps_low   = flow_bps < flow_bps.quantile(0.40)
#     df["dataset_public"] = (dur_high & bps_low).astype(int)

#     # ── ML signals — derived from network stats, NO label used ────────────────
#     # Normalise flow_bps and total_pkts to [0,1] for use as signal proxies
#     bps_norm  = (flow_bps  - flow_bps.min())  / (flow_bps.max()  - flow_bps.min()  + 1e-9)
#     pkts_norm = (total_pkts - total_pkts.min()) / (total_pkts.max() - total_pkts.min() + 1e-9)
#     dur_norm  = (flow_dur  - flow_dur.min())  / (flow_dur.max()  - flow_dur.min()  + 1e-9)

#     # accuracy_drift: high packet variance → model sees OOD data → higher drift
#     pkt_rolling_std = total_pkts.rolling(50, min_periods=1).std().fillna(0)
#     pkt_std_norm = (pkt_rolling_std - pkt_rolling_std.min()) / \
#                    (pkt_rolling_std.max() - pkt_rolling_std.min() + 1e-9)
#     noise = rng.normal(0, 0.04, n)
#     df["accuracy_drift"] = np.clip(0.05 + 0.40 * pkt_std_norm.values + noise, 0, 1).round(4)

#     # entropy: high bytes/s with short duration = entropy spike
#     raw_entropy = 0.10 + 0.60 * bps_norm.values + 0.20 * (1 - dur_norm.values)
#     df["entropy"] = np.clip(raw_entropy + rng.normal(0, 0.05, n), 0, 1).round(4)

#     # confidence_variance: inversely related to packet count (more traffic = less confident)
#     df["confidence_variance"] = np.clip(
#         0.90 - 0.55 * pkts_norm.values + rng.normal(0, 0.05, n), 0, 1
#     ).round(4)

#     # training_time: longer flows → more data → longer retraining
#     df["training_time"] = np.clip(
#         200 + 500 * dur_norm.values + rng.normal(0, 40, n), 60, 900
#     ).round(2)

#     # ── Label — ONLY used here, never above ───────────────────────────────────
#     label_series = raw.get("Label", pd.Series("BENIGN", index=raw.index)).str.strip()
#     df["unsafe"]  = label_series.map(lambda l: ATTACK_LABELS.get(l, 0)).values
#     df["_source"] = "real_cicids"

#     return df


# # ──────────────────────────────────────────────────────────────────────────────
# # PART 2 — SYNTHETIC DATA  (30%)
# # Research-based distributions for ML deployment attack scenarios
# # ──────────────────────────────────────────────────────────────────────────────

# SCENARIO_PARAMS = {
#     # scenario             weight  unsafe  net(mu,sd)       cpu(mu,sd)    perm_p  pub_p
#     "model_poisoning"   : (0.20,   1,     (0.62, 0.22),   (0.55, 0.22),  0.50,   0.25),
#     "data_exfil"        : (0.20,   1,     (0.68, 0.20),   (0.60, 0.22),  0.55,   0.20),
#     "adversarial_input" : (0.15,   1,     (0.45, 0.22),   (0.42, 0.22),  0.35,   0.45),
#     "api_abuse"         : (0.15,   1,     (0.55, 0.22),   (0.50, 0.22),  0.45,   0.35),
#     "benign_deploy"     : (0.30,   0,     (0.30, 0.20),   (0.28, 0.18),  0.12,   0.65),
# }

# # ML signal distributions per label — with WIDE std so classes overlap
# ML_SIGNALS = {
#     #           (drift_mu, drift_sd, ent_mu, ent_sd, conf_mu, conf_sd, tt_mu, tt_sd)
#     1: (0.28,   0.14,   0.60,   0.18,   0.50,   0.16,   420,   90),
#     0: (0.10,   0.10,   0.32,   0.16,   0.78,   0.14,   310,   80),
# }


# def generate_synthetic(n_rows: int) -> pd.DataFrame:
#     """
#     Generate synthetic ML-deployment scenarios.
#     Features are sampled from overlapping distributions — label is NOT used
#     to branch feature generation deterministically.
#     """
#     rows = []
#     scenarios = list(SCENARIO_PARAMS.keys())
#     weights    = [SCENARIO_PARAMS[s][0] for s in scenarios]
#     chosen     = rng.choice(scenarios, size=n_rows, p=weights)

#     for sc in chosen:
#         w, unsafe, (net_mu, net_sd), (cpu_mu, cpu_sd), perm_p, pub_p = SCENARIO_PARAMS[sc]

#         # Binary network/system features from noisy thresholds
#         network_anomaly   = int(rng.normal(net_mu, net_sd) > 0.50)
#         cpu_spike         = int(rng.normal(cpu_mu, cpu_sd) > 0.50)
#         permission_change = int(rng.random() < perm_p)
#         dataset_public    = int(rng.random() < pub_p)

#         # ML signals — sampled from label-specific distributions WITH wide std
#         # Wide std ensures overlap → model must actually learn, not memorise
#         dm, dsd, em, esd, cm, csd, tm, tsd = ML_SIGNALS[unsafe]

#         accuracy_drift      = float(np.clip(rng.normal(dm,  dsd),  0, 1))
#         entropy             = float(np.clip(rng.normal(em,  esd),  0, 1))
#         confidence_variance = float(np.clip(rng.normal(cm,  csd),  0, 1))
#         training_time       = float(np.clip(rng.normal(tm,  tsd),  60, 900))

#         rows.append({
#             "network_anomaly"    : network_anomaly,
#             "cpu_spike"          : cpu_spike,
#             "permission_change"  : permission_change,
#             "dataset_public"     : dataset_public,
#             "accuracy_drift"     : round(accuracy_drift, 4),
#             "entropy"            : round(entropy, 4),
#             "confidence_variance": round(confidence_variance, 4),
#             "training_time"      : round(training_time, 2),
#             "unsafe"             : unsafe,
#             "_source"            : f"synth_{sc}",
#         })

#     return pd.DataFrame(rows)


# # ──────────────────────────────────────────────────────────────────────────────
# # PART 3 — MERGE, SHUFFLE, SAVE
# # ──────────────────────────────────────────────────────────────────────────────

# FINAL_COLUMNS = [
#     "network_anomaly", "cpu_spike", "permission_change", "dataset_public",
#     "accuracy_drift", "entropy", "confidence_variance", "training_time",
#     "unsafe", "_source",
# ]

# TARGET_TOTAL = 10_000
# REAL_FRAC    = 0.70
# SYNTH_FRAC   = 0.30


# def build_hybrid_dataset() -> pd.DataFrame:
#     print("=" * 60)
#     print("BUILDING HYBRID DATASET")
#     print("=" * 60)

#     # ── Real rows ──────────────────────────────────────────────
#     print("\n[1/3] Loading CICIDS2017 real data …")
#     raw_cicids = load_cicids(CICIDS_DIR)
#     real_df = engineer_cicids_features(raw_cicids)

#     n_real_target = int(TARGET_TOTAL * REAL_FRAC)
#     if len(real_df) >= n_real_target:
#         real_df = real_df.sample(n=n_real_target, random_state=RANDOM_SEED)
#     else:
#         # Oversample if we got fewer rows than needed
#         real_df = real_df.sample(n=n_real_target, replace=True, random_state=RANDOM_SEED)

#     print(f"  Real rows (after sampling): {len(real_df):,}")

#     # ── Synthetic rows ─────────────────────────────────────────
#     print("\n[2/3] Generating synthetic ML-signal rows …")
#     n_synth = TARGET_TOTAL - len(real_df)
#     synth_df = generate_synthetic(n_synth)
#     print(f"  Synthetic rows: {len(synth_df):,}")

#     # ── Merge ──────────────────────────────────────────────────
#     print("\n[3/3] Merging and saving …")
#     hybrid = pd.concat([real_df[FINAL_COLUMNS], synth_df[FINAL_COLUMNS]],
#                        ignore_index=True)
#     hybrid = hybrid.sample(frac=1, random_state=RANDOM_SEED).reset_index(drop=True)

#     hybrid.to_csv(OUTPUT_PATH, index=False)
#     print(f"\n✅  Saved → {OUTPUT_PATH}  ({len(hybrid):,} rows)")

#     return hybrid


# # ──────────────────────────────────────────────────────────────────────────────
# # ANALYSIS HELPER  (matches analyze_dataset() in scenario_generator.py)
# # ──────────────────────────────────────────────────────────────────────────────

# def analyze_dataset(df: pd.DataFrame):
#     print("\n" + "=" * 60)
#     print("DATASET ANALYSIS")
#     print("=" * 60)

#     print(f"\nTotal rows  : {len(df):,}")
#     print(f"Unsafe (1)  : {df['unsafe'].sum():,}  ({df['unsafe'].mean()*100:.1f}%)")
#     print(f"Safe   (0)  : {(df['unsafe']==0).sum():,}  ({(df['unsafe']==0).mean()*100:.1f}%)")

#     print("\n── Source split ──")
#     src_counts = df["_source"].value_counts()
#     real_count  = src_counts[src_counts.index.str.startswith("real")].sum()
#     synth_count = src_counts[src_counts.index.str.startswith("synth")].sum()
#     print(f"  Real  (CICIDS2017) : {real_count:,}  ({real_count/len(df)*100:.1f}%)")
#     print(f"  Synth (generated)  : {synth_count:,}  ({synth_count/len(df)*100:.1f}%)")

#     print("\n── Feature means by label ──")
#     feat_cols = ["network_anomaly", "cpu_spike", "permission_change", "dataset_public",
#                  "accuracy_drift", "entropy", "confidence_variance", "training_time"]
#     print(df.groupby("unsafe")[feat_cols].mean().round(3).to_string())


# # ──────────────────────────────────────────────────────────────────────────────

# if __name__ == "__main__":
#     hybrid_df = build_hybrid_dataset()
#     analyze_dataset(hybrid_df)


#mix dataset 
import numpy as np
import pandas as pd
from pathlib import Path

rng = np.random.default_rng(42)
OUTPUT_PATH = Path("data/hybrid_dataset.csv")

def sigmoid(x):
    return 1 / (1 + np.exp(-x))

def compute_risk(row):
    score = (
        0.35 * row["accuracy_drift"] +
        0.25 * row["prediction_entropy"] +
        0.20 * row["confidence_variance"] +
        0.30 * row["cpu_spike"] +
        0.30 * row["permission_change"] +
        0.15 * row["dataset_public"] +
        0.15 * row["model_access_count"]
    )
    return np.clip(sigmoid(5 * (score - 0.4)), 0.02, 0.98)

def generate(n=50000):
    rows = []

    for _ in range(n):
        # clearer separation
        if rng.random() < 0.6:  # unsafe-heavy but balanced
            acc = rng.uniform(0.3, 0.9)
            ent = rng.uniform(0.4, 0.9)
            var = rng.uniform(0.3, 0.8)
        else:
            acc = rng.uniform(0.0, 0.3)
            ent = rng.uniform(0.0, 0.3)
            var = rng.uniform(0.0, 0.3)

        access = rng.uniform(0.2, 0.9)

        cpu = int(rng.random() < (0.2 + 0.6*acc))
        perm = int(rng.random() < (0.2 + 0.6*ent))
        pub = int(rng.random() < (0.1 + 0.5*var))

        row = {
            "accuracy_drift": acc,
            "prediction_entropy": ent,
            "confidence_variance": var,
            "training_time": rng.uniform(250, 650),
            "model_access_count": access,
            "cpu_spike": cpu,
            "permission_change": perm,
            "dataset_public": pub,
        }

        prob = compute_risk(row)
        unsafe = int(rng.random() < prob)

        # small noise only
        if rng.random() < 0.02:
            unsafe = 1 - unsafe

        row["unsafe"] = unsafe
        rows.append(row)

    df = pd.DataFrame(rows)
    df.to_csv(OUTPUT_PATH, index=False)
    print("✅ Dataset ready:", len(df))
    return df

def build_hybrid_dataset(n_rows=50000):
    return generate(n_rows)