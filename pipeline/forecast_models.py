"""
50-Year Walk-Forward Forecasting Models & Analytics Engine for S&P 500.

Reads `data/processed/sp500_indicators_full.csv` (1972–present) and
`data/processed/sp500_indicators_50y.csv` (last 50 years), runs strict
zero-leakage walk-forward validation across 4 horizons (3M, 12M, 3Y, 10Y),
computes correlations, feature attributions, regime scores, and exports
`data/processed/dashboard_payload.json` for the interactive forecasting dashboard.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import RidgeCV
from sklearn.preprocessing import StandardScaler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = ROOT_DIR / "data" / "processed"

# Metadata for the 14 core 50-year leading indicators
INDICATOR_META: list[dict[str, Any]] = [
    {
        "id": "YIELD_CURVE_10Y3M",
        "label": "10Y–3M Yield Curve",
        "category": "Rates & Cycle",
        "unit": "%",
        "bullish_dir": 1,
        "source": "FRED (GS10 − TB3MS)",
        "description": "Treasury term spread; inversions historically precede recessions by 6–18 months.",
        "sim_min": -2.5,
        "sim_max": 4.5,
        "sim_step": 0.1,
    },
    {
        "id": "FEDFUNDS_12M_CHG",
        "label": "Fed Funds 12M Change",
        "category": "Rates & Cycle",
        "unit": "pp",
        "bullish_dir": -1,
        "source": "FRED (FEDFUNDS)",
        "description": "Year-over-year change in policy rate; aggressive tightening compresses multiples.",
        "sim_min": -5.0,
        "sim_max": 5.0,
        "sim_step": 0.25,
    },
    {
        "id": "CREDIT_SPREAD_BAA_AAA",
        "label": "Baa–Aaa Credit Spread",
        "category": "Credit & Liquidity",
        "unit": "%",
        "bullish_dir": -1,
        "source": "FRED (BAA − AAA)",
        "description": "Corporate credit risk premium; widening spreads signal balance-sheet stress.",
        "sim_min": 0.3,
        "sim_max": 3.5,
        "sim_step": 0.05,
    },
    {
        "id": "NFCI",
        "label": "Chicago Fed NFCI",
        "category": "Credit & Liquidity",
        "unit": "σ",
        "bullish_dir": -1,
        "source": "FRED (NFCI)",
        "description": "Composite financial conditions index; negative values indicate loose conditions.",
        "sim_min": -1.0,
        "sim_max": 3.5,
        "sim_step": 0.05,
    },
    {
        "id": "REAL_M2_YOY",
        "label": "Real M2 Money Growth",
        "category": "Credit & Liquidity",
        "unit": "%",
        "bullish_dir": 1,
        "source": "FRED (M2SL − CPI)",
        "description": "Inflation-adjusted liquidity growth; rapid expansion supports risk-asset multiples.",
        "sim_min": -10.0,
        "sim_max": 25.0,
        "sim_step": 0.5,
    },
    {
        "id": "PERMIT_YOY",
        "label": "Building Permits YoY",
        "category": "Real Economy",
        "unit": "%",
        "bullish_dir": 1,
        "source": "FRED (PERMIT)",
        "description": "Leading housing construction indicator; contracts early ahead of business cycles.",
        "sim_min": -50.0,
        "sim_max": 60.0,
        "sim_step": 1.0,
    },
    {
        "id": "ICSA_YOY",
        "label": "Initial Jobless Claims YoY",
        "category": "Real Economy",
        "unit": "%",
        "bullish_dir": -1,
        "source": "FRED (ICSA)",
        "description": "High-frequency labor turning point; sharp YoY surges mark recession onset.",
        "sim_min": -40.0,
        "sim_max": 120.0,
        "sim_step": 2.0,
    },
    {
        "id": "INDPRO_YOY",
        "label": "Industrial Production YoY",
        "category": "Real Economy",
        "unit": "%",
        "bullish_dir": 1,
        "source": "FRED (INDPRO)",
        "description": "Manufacturing & industrial output growth tracking cyclical corporate revenues.",
        "sim_min": -15.0,
        "sim_max": 15.0,
        "sim_step": 0.5,
    },
    {
        "id": "SHILLER_CAPE",
        "label": "Shiller CAPE Ratio",
        "category": "Valuation",
        "unit": "x",
        "bullish_dir": -1,
        "source": "Robert Shiller (ie_data.xls)",
        "description": "Cyclically adjusted 10Y real P/E; top inverse predictor of 10-year returns.",
        "sim_min": 8.0,
        "sim_max": 45.0,
        "sim_step": 0.5,
    },
    {
        "id": "EXCESS_CAPE_YIELD",
        "label": "Excess CAPE Yield",
        "category": "Valuation",
        "unit": "%",
        "bullish_dir": 1,
        "source": "Shiller + FRED (GS10, CPI)",
        "description": "CAPE earnings yield minus real 10Y Treasury yield; measures relative equity value.",
        "sim_min": -2.0,
        "sim_max": 10.0,
        "sim_step": 0.2,
    },
    {
        "id": "HH_EQUITY_ALLOC",
        "label": "Household Equity Allocation",
        "category": "Valuation",
        "unit": "%",
        "bullish_dir": -1,
        "source": "FRED Z.1 (BOGZ1FL153064486Q)",
        "description": "Household equity share of financial assets; extreme crowding lowers 10Y returns.",
        "sim_min": 15.0,
        "sim_max": 55.0,
        "sim_step": 0.5,
    },
    {
        "id": "SP500_DIST_12MA",
        "label": "S&P 500 vs 12M Avg",
        "category": "Market Internals",
        "unit": "%",
        "bullish_dir": 1,
        "source": "FRED / Shiller (SP500)",
        "description": "Price distance above/below 12-month trend; captures regime momentum.",
        "sim_min": -30.0,
        "sim_max": 25.0,
        "sim_step": 0.5,
    },
    {
        "id": "REALIZED_VOL_6M",
        "label": "6M Realized Volatility",
        "category": "Market Internals",
        "unit": "%",
        "bullish_dir": -1,
        "source": "Derived (SP500)",
        "description": "Annualized 6-month return volatility; spikes accompany market stress regimes.",
        "sim_min": 4.0,
        "sim_max": 35.0,
        "sim_step": 0.5,
    },
    {
        "id": "UMCSENT",
        "label": "Consumer Sentiment",
        "category": "Sentiment",
        "unit": "idx",
        "bullish_dir": -1,
        "source": "FRED (UMCSENT)",
        "description": "U. of Michigan Consumer Sentiment; depressed troughs often act as contrarian signals.",
        "sim_min": 45.0,
        "sim_max": 115.0,
        "sim_step": 1.0,
    },
]

# Horizon definitions: target col, horizon months, feature subset, minimum training samples, ensemble weights
HORIZONS: dict[str, dict[str, Any]] = {
    "3M": {
        "label": "3-Month Forward",
        "target_col": "FWD_RET_3M",
        "months": 3,
        "annualized": False,
        "features": [
            "YIELD_CURVE_10Y3M",
            "FEDFUNDS_12M_CHG",
            "CREDIT_SPREAD_BAA_AAA",
            "NFCI",
            "REAL_M2_YOY",
            "PERMIT_YOY",
            "ICSA_YOY",
            "SP500_DIST_12MA",
            "REALIZED_VOL_6M",
            "UMCSENT",
        ],
        "min_train": 60,
        "ridge_alphas": [200.0, 600.0, 1500.0, 4000.0, 10000.0],
        "weights": {"ridge": 0.40, "rf": 0.20, "combo": 0.40},
        "clip": (-15.0, 18.0),
    },
    "12M": {
        "label": "12-Month Forward",
        "target_col": "FWD_RET_12M",
        "months": 12,
        "annualized": False,
        "features": [
            "YIELD_CURVE_10Y3M",
            "FEDFUNDS_12M_CHG",
            "CREDIT_SPREAD_BAA_AAA",
            "NFCI",
            "REAL_M2_YOY",
            "PERMIT_YOY",
            "ICSA_YOY",
            "INDPRO_YOY",
            "SHILLER_CAPE",
            "EXCESS_CAPE_YIELD",
            "SP500_DIST_12MA",
            "REALIZED_VOL_6M",
            "UMCSENT",
        ],
        "min_train": 72,
        "ridge_alphas": [200.0, 600.0, 1500.0, 4000.0, 10000.0],
        "weights": {"ridge": 0.40, "rf": 0.20, "combo": 0.40},
        "clip": (-25.0, 32.0),
    },
    "3Y": {
        "label": "3-Year Annualized",
        "target_col": "FWD_RET_3Y_ANN",
        "months": 36,
        "annualized": True,
        "features": [
            "SHILLER_CAPE",
            "EXCESS_CAPE_YIELD",
            "HH_EQUITY_ALLOC",
            "YIELD_CURVE_10Y3M",
            "CREDIT_SPREAD_BAA_AAA",
            "PERMIT_YOY",
            "FEDFUNDS_12M_CHG",
            "REALIZED_VOL_6M",
        ],
        "min_train": 96,
        "ridge_alphas": [100.0, 300.0, 1000.0, 3000.0, 8000.0],
        "weights": {"ridge": 0.45, "rf": 0.20, "combo": 0.35},
        "clip": (-12.0, 22.0),
    },
    "10Y": {
        "label": "10-Year Annualized",
        "target_col": "FWD_RET_10Y_ANN",
        "months": 120,
        "annualized": True,
        "features": [
            "SHILLER_CAPE",
            "EXCESS_CAPE_YIELD",
            "HH_EQUITY_ALLOC",
            "YIELD_CURVE_10Y3M",
            "CREDIT_SPREAD_BAA_AAA",
        ],
        "min_train": 108,
        "ridge_alphas": [20.0, 75.0, 250.0, 800.0, 2500.0],
        "weights": {"ridge": 0.50, "rf": 0.15, "combo": 0.35},
        "clip": (-4.0, 18.0),
    },
}

# Domain signs for transparent composite leading index (higher = more constructive for S&P 500)
CYCLICAL_SIGNS = {
    "YIELD_CURVE_10Y3M": 1.0,
    "FEDFUNDS_12M_CHG": -1.0,
    "CREDIT_SPREAD_BAA_AAA": -1.0,
    "NFCI": -1.0,
    "REAL_M2_YOY": 1.0,
    "PERMIT_YOY": 1.0,
    "ICSA_YOY": -1.0,
    "SP500_DIST_12MA": 1.0,
}

VALUATION_SIGNS = {
    "SHILLER_CAPE": -1.0,
    "EXCESS_CAPE_YIELD": 1.0,
    "HH_EQUITY_ALLOC": -1.0,
}


def safe_float(val: Any, ndigits: int = 3) -> float | None:
    if val is None or (isinstance(val, float) and (np.isnan(val) or np.isinf(val))):
        return None
    try:
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return None
        return round(f, ndigits)
    except Exception:
        return None


def compute_composite_scores(df: pd.DataFrame) -> pd.DataFrame:
    """Compute expanding-percentile Cyclical Leading Score & Structural Valuation Score (0–100)."""
    out = pd.DataFrame(index=df.index)

    def _score_group(signs: dict[str, float]) -> pd.Series:
        pct_cols = []
        for col, sgn in signs.items():
            # Expanding percentile rank using strictly historical data up to t (min 36 months)
            s = df[col] * sgn
            pct = s.expanding(min_periods=36).apply(
                lambda arr: float(np.mean(arr <= arr[-1]) * 100.0), raw=True
            )
            pct_cols.append(pct)
        return pd.concat(pct_cols, axis=1).mean(axis=1)

    out["CYCLICAL_SCORE"] = _score_group(CYCLICAL_SIGNS)
    out["VALUATION_SCORE"] = _score_group(VALUATION_SIGNS)
    # Blended 12M-oriented score (75% cyclical, 25% valuation)
    out["COMPOSITE_SCORE"] = 0.75 * out["CYCLICAL_SCORE"] + 0.25 * out["VALUATION_SCORE"]
    return out


def compute_horizon_composite_raw(df_sub: pd.DataFrame, features: list[str]) -> pd.Series:
    """Domain-signed standardized composite index for a given feature subset."""
    dir_map = {m["id"]: float(m["bullish_dir"]) for m in INDICATOR_META}
    signed_cols = [df_sub[f] * dir_map.get(f, 1.0) for f in features]
    return pd.concat(signed_cols, axis=1).mean(axis=1)


def run_walk_forward_horizon(
    df_full: pd.DataFrame,
    df_50y_index: pd.DatetimeIndex,
    h_key: str,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Strict zero-leakage expanding-window walk-forward forecast for horizon h_key."""
    target = cfg["target_col"]
    h_months = cfg["months"]
    features = cfg["features"]
    min_train = cfg["min_train"]
    w = cfg["weights"]
    clip_lo, clip_hi = cfg["clip"]

    work = df_full[features + [target]].copy()
    dates = work.index
    n = len(work)

    # Pre-allocate OOS prediction series
    pred_ridge = np.full(n, np.nan)
    pred_rf = np.full(n, np.nan)
    pred_comp = np.full(n, np.nan)
    pred_ens = np.full(n, np.nan)

    # Refit every 6 months for speed & stability (while scoring every single month strictly OOS!)
    refit_stride = 6
    cached_scaler: StandardScaler | None = None
    cached_ridge: RidgeCV | None = None
    cached_rf: RandomForestRegressor | None = None
    cached_combo_slopes: np.ndarray | None = None
    cached_combo_mean: float = 0.0
    last_fit_i = -999

    for i in range(n):
        # Strictly zero-leakage cutoff: only training rows whose target is fully realized by date i
        train_end = i - h_months
        if train_end < min_train:
            continue

        x_now = work.iloc[i][features].values.astype(float)
        if np.any(np.isnan(x_now)):
            continue

        need_refit = (i - last_fit_i >= refit_stride) or (i == n - 1) or (cached_ridge is None)
        if need_refit:
            train_slice = work.iloc[: train_end + 1].dropna(subset=features + [target])
            if len(train_slice) < min_train:
                continue

            X_tr_raw = train_slice[features].values.astype(float)
            y_tr = train_slice[target].values.astype(float)

            scaler = StandardScaler()
            X_tr = np.clip(scaler.fit_transform(X_tr_raw), -3.5, 3.5)

            ridge = RidgeCV(alphas=cfg["ridge_alphas"])
            ridge.fit(X_tr, y_tr)

            rf = RandomForestRegressor(
                n_estimators=40,
                max_depth=2,
                min_samples_leaf=max(24, len(train_slice) // 14),
                max_features="sqrt",
                random_state=42,
                n_jobs=1,
            )
            rf.fit(X_tr, y_tr)

            # Rapach-Strauss-Zhou (2010) Forecast Combination:
            # Fit heavily shrunk univariate predictive regression on each standardized indicator
            # and average their forecasts (reduces estimation variance OOS).
            y_mean = float(np.mean(y_tr))
            y_centered = y_tr - y_mean
            shrink = 0.35 if h_months <= 12 else 0.65
            uni_slopes = np.array(
                [
                    shrink * float(np.mean(X_tr[:, j] * y_centered)) / (float(np.var(X_tr[:, j])) + 0.5)
                    for j in range(X_tr.shape[1])
                ]
            )

            cached_scaler = scaler
            cached_ridge = ridge
            cached_rf = rf
            cached_combo_slopes = uni_slopes
            cached_combo_mean = y_mean
            last_fit_i = i

        assert cached_scaler is not None and cached_ridge is not None and cached_rf is not None
        assert cached_combo_slopes is not None

        x_std = np.clip(cached_scaler.transform(x_now.reshape(1, -1)), -3.5, 3.5)
        p_r = float(np.clip(cached_ridge.predict(x_std)[0], clip_lo, clip_hi))
        p_f = float(np.clip(cached_rf.predict(x_std)[0], clip_lo, clip_hi))
        p_c = float(
            np.clip(cached_combo_mean + float(np.mean(cached_combo_slopes * x_std[0])), clip_lo, clip_hi)
        )

        p_e = w["ridge"] * p_r + w["rf"] * p_f + w["combo"] * p_c
        pred_ridge[i] = p_r
        pred_rf[i] = p_f
        pred_comp[i] = p_c
        pred_ens[i] = p_e

    res_df = pd.DataFrame(
        {
            "actual": work[target].values,
            "ridge": pred_ridge,
            "rf": pred_rf,
            "combo": pred_comp,
            "ensemble": pred_ens,
        },
        index=dates,
    )

    # Slice to exact 50-year window for evaluation & charting
    res_50y = res_df.reindex(df_50y_index)

    # Compute OOS validation metrics on rows where both actual & prediction exist
    def _metrics(col: str) -> dict[str, Any]:
        valid = res_50y[["actual", col]].dropna()
        if len(valid) < 12:
            return {"n": int(len(valid)), "r2": None, "ic": None, "rmse": None, "hit_rate": None}
        y = valid["actual"].values
        p = valid[col].values
        ss_res = float(np.sum((y - p) ** 2))
        ss_tot = float(np.sum((y - np.mean(y)) ** 2))
        r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
        rmse = float(np.sqrt(np.mean((y - p) ** 2)))
        ic_val, _ = spearmanr(y, p)
        hit = float(np.mean((p >= 0) == (y >= 0)) * 100.0)
        return {
            "n": int(len(valid)),
            "r2": safe_float(r2, 3),
            "ic": safe_float(ic_val, 3),
            "rmse": safe_float(rmse, 2),
            "hit_rate": safe_float(hit, 1),
        }

    metrics = {
        "ensemble": _metrics("ensemble"),
        "ridge": _metrics("ridge"),
        "rf": _metrics("rf"),
        "combo": _metrics("combo"),
    }

    # Centered empirical prediction intervals from OOS residuals (ensures p10 < p25 < median < p75 < p90)
    valid_ens = res_50y[["actual", "ensemble"]].dropna()
    residuals = (valid_ens["actual"] - valid_ens["ensemble"]).values
    med_err = float(np.median(residuals))
    centered_res = residuals - med_err
    q10, q25, q75, q90 = [float(np.percentile(centered_res, q)) for q in (10, 25, 75, 90)]

    # Fit final full-history Ridge model (all realized rows up to present) for attribution & What-If Simulator
    final_train = work.dropna(subset=features + [target])
    final_scaler = StandardScaler()
    X_fin = np.clip(final_scaler.fit_transform(final_train[features].values.astype(float)), -3.5, 3.5)
    y_fin = final_train[target].values.astype(float)
    final_ridge = RidgeCV(alphas=cfg["ridge_alphas"])
    final_ridge.fit(X_fin, y_fin)

    # Latest point live forecast & exact linear attribution
    latest_row = work.iloc[-1]
    x_latest_raw = latest_row[features].values.astype(float)
    x_latest_std = np.clip(final_scaler.transform(x_latest_raw.reshape(1, -1)), -3.5, 3.5)[0]

    latest_ens = float(res_50y["ensemble"].iloc[-1])
    latest_ridge = float(res_50y["ridge"].iloc[-1])
    latest_rf = float(res_50y["rf"].iloc[-1])
    latest_comp = float(res_50y["combo"].iloc[-1])

    attributions = []
    meta_map = {m["id"]: m for m in INDICATOR_META}
    for idx_f, f_id in enumerate(features):
        contrib = float(final_ridge.coef_[idx_f] * x_latest_std[idx_f])
        attributions.append(
            {
                "id": f_id,
                "label": meta_map[f_id]["label"],
                "category": meta_map[f_id]["category"],
                "value": safe_float(x_latest_raw[idx_f], 2),
                "unit": meta_map[f_id]["unit"],
                "zscore": safe_float(x_latest_std[idx_f], 2),
                "coef": safe_float(final_ridge.coef_[idx_f], 3),
                "contribution": safe_float(contrib, 2),
            }
        )
    attributions.sort(key=lambda d: abs(d["contribution"] or 0.0), reverse=True)

    logger.info(
        "Horizon %s | Latest Ensemble: %+.2f%% (80%% CI: [%+.1f%%, %+.1f%%]) | OOS IC=%.3f, Hit=%.1f%%, R2=%.3f",
        h_key,
        latest_ens,
        latest_ens + q10,
        latest_ens + q90,
        metrics["ensemble"]["ic"] or 0.0,
        metrics["ensemble"]["hit_rate"] or 0.0,
        metrics["ensemble"]["r2"] or 0.0,
    )

    return {
        "key": h_key,
        "label": cfg["label"],
        "months": h_months,
        "annualized": cfg["annualized"],
        "latest": {
            "ensemble": safe_float(latest_ens, 2),
            "ridge": safe_float(latest_ridge, 2),
            "rf": safe_float(latest_rf, 2),
            "combo": safe_float(latest_comp, 2),
            "p10": safe_float(latest_ens + q10, 2),
            "p25": safe_float(latest_ens + q25, 2),
            "p75": safe_float(latest_ens + q75, 2),
            "p90": safe_float(latest_ens + q90, 2),
            "hist_mean": safe_float(float(np.mean(y_fin)), 2),
        },
        "residual_quantiles": {
            "q10": safe_float(q10, 2),
            "q25": safe_float(q25, 2),
            "q75": safe_float(q75, 2),
            "q90": safe_float(q90, 2),
        },
        "metrics": metrics,
        "attributions": attributions,
        "simulator_model": {
            "intercept": safe_float(float(final_ridge.intercept_), 4),
            "features": features,
            "means": [safe_float(m, 4) for m in final_scaler.mean_],
            "stds": [safe_float(s, 4) for s in final_scaler.scale_],
            "coefs": [safe_float(c, 4) for c in final_ridge.coef_],
            "clip": list(cfg["clip"]),
        },
        "series": {
            "actual": [safe_float(v, 2) for v in res_50y["actual"].values],
            "ensemble": [safe_float(v, 2) for v in res_50y["ensemble"].values],
            "ridge": [safe_float(v, 2) for v in res_50y["ridge"].values],
            "rf": [safe_float(v, 2) for v in res_50y["rf"].values],
            "combo": [safe_float(v, 2) for v in res_50y["combo"].values],
        },
    }


def compute_oos_strategy_backtest(
    df_50y: pd.DataFrame, ens_12m: list[float | None], scores_50y: pd.DataFrame
) -> dict[str, Any]:
    """
    Compare Buy & Hold S&P 500 vs. Walk-Forward Regime-Tilted Strategy (OOS only).
    Allocation rule uses strictly past-known 12M ensemble forecast & Cyclical Leading Score:
      - Forecast >= +6% and Cyclical >= 45  -> 100% S&P 500
      - Forecast in [0%, +6%)               ->  75% S&P 500 / 25% T-Bill
      - Forecast < 0%                       ->  40% S&P 500 / 60% T-Bill
    """
    sp = df_50y["SP500"].values
    tbill_m = (df_50y["TB3MS"].fillna(0.0).values / 100.0) / 12.0
    cyc = scores_50y["CYCLICAL_SCORE"].values
    dates = df_50y.index.strftime("%Y-%m-%d").tolist()

    # Find first index where 12M OOS ensemble prediction exists
    start_idx = next((i for i, v in enumerate(ens_12m) if v is not None), 120)
    n = len(df_50y)

    bh_eq = [100.0]
    strat_eq = [100.0]
    alloc_hist = []
    bh_rets = []
    strat_rets = []
    bt_dates = [dates[start_idx]]

    for i in range(start_idx, n - 1):
        pred = ens_12m[i]
        c_score = cyc[i] if not np.isnan(cyc[i]) else 50.0
        if pred is None:
            w_eq = 0.75
        elif pred >= 6.0 and c_score >= 40.0:
            w_eq = 1.00
        elif pred >= 0.0:
            w_eq = 0.75
        else:
            w_eq = 0.40

        alloc_hist.append(round(w_eq * 100.0, 0))
        r_sp = (sp[i + 1] / sp[i]) - 1.0
        r_rf = tbill_m[i]
        r_st = w_eq * r_sp + (1.0 - w_eq) * r_rf

        bh_rets.append(r_sp)
        strat_rets.append(r_st)
        bh_eq.append(bh_eq[-1] * (1.0 + r_sp))
        strat_eq.append(strat_eq[-1] * (1.0 + r_st))
        bt_dates.append(dates[i + 1])

    def _perf(eq_curve: list[float], monthly_rets: list[float]) -> dict[str, Any]:
        arr = np.array(eq_curve)
        rets = np.array(monthly_rets)
        years = len(rets) / 12.0
        cagr = ((arr[-1] / arr[0]) ** (1.0 / years) - 1.0) * 100.0
        vol = float(np.std(rets) * np.sqrt(12) * 100.0)
        rf_avg = float(np.mean(tbill_m[start_idx : n - 1]) * 12 * 100.0)
        sharpe = (cagr - rf_avg) / vol if vol > 0 else 0.0
        running_max = np.maximum.accumulate(arr)
        dd = (arr / running_max - 1.0) * 100.0
        max_dd = float(np.min(dd))
        return {
            "cagr": safe_float(cagr, 2),
            "vol": safe_float(vol, 2),
            "sharpe": safe_float(sharpe, 2),
            "max_drawdown": safe_float(max_dd, 1),
            "final_value": safe_float(arr[-1], 1),
        }

    return {
        "start_date": bt_dates[0],
        "end_date": bt_dates[-1],
        "dates": bt_dates,
        "buy_hold": [safe_float(v, 2) for v in bh_eq],
        "strategy": [safe_float(v, 2) for v in strat_eq],
        "avg_equity_weight": safe_float(float(np.mean(alloc_hist)), 1),
        "metrics": {
            "buy_hold": _perf(bh_eq, bh_rets),
            "strategy": _perf(strat_eq, strat_rets),
        },
    }


def main() -> None:
    df_full = pd.read_csv(PROCESSED_DIR / "sp500_indicators_full.csv", index_col=0, parse_dates=True)
    df_50y = pd.read_csv(PROCESSED_DIR / "sp500_indicators_50y.csv", index_col=0, parse_dates=True)
    meta = json.loads((PROCESSED_DIR / "metadata.json").read_text())

    # 1. Compute composite scores across full history, slice to 50Y
    scores_full = compute_composite_scores(df_full)
    scores_50y = scores_full.reindex(df_50y.index)

    # 2. Run walk-forward models for all 4 horizons
    horizon_results: dict[str, Any] = {}
    for h_key, cfg in HORIZONS.items():
        horizon_results[h_key] = run_walk_forward_horizon(df_full, df_50y.index, h_key, cfg)

    # 3. Compute 50-year Lead-Lag Correlation Matrix (Spearman & Pearson across all 14 indicators x 4 horizons)
    corr_matrix = []
    for ind in INDICATOR_META:
        col = ind["id"]
        row_corr: dict[str, Any] = {
            "id": col,
            "label": ind["label"],
            "category": ind["category"],
            "corrs": {},
        }
        for h_key, cfg in HORIZONS.items():
            tcol = cfg["target_col"]
            sub = df_50y[[col, tcol]].dropna()
            r_s, _ = spearmanr(sub[col], sub[tcol])
            row_corr["corrs"][h_key] = safe_float(r_s, 3)
        corr_matrix.append(row_corr)

    # 4. Indicator Scorecard & 50-Year Series Export
    indicators_export = []
    for ind in INDICATOR_META:
        col = ind["id"]
        s = df_50y[col]
        curr = float(s.iloc[-1])
        prev_12m = float(s.iloc[-13]) if len(s) > 13 else curr
        mean_50 = float(s.mean())
        std_50 = float(s.std())
        z_50 = (curr - mean_50) / std_50 if std_50 > 0 else 0.0
        pct_50 = float((s <= curr).mean() * 100.0)

        # Signal classification based on bullish_dir * z_50
        directed_z = z_50 * ind["bullish_dir"]
        if directed_z >= 0.45:
            signal = "Bullish"
        elif directed_z <= -0.45:
            signal = "Bearish"
        else:
            signal = "Neutral"

        c_entry = next(x for x in corr_matrix if x["id"] == col)
        indicators_export.append(
            {
                **ind,
                "current": safe_float(curr, 2),
                "change_12m": safe_float(curr - prev_12m, 2),
                "mean_50y": safe_float(mean_50, 2),
                "std_50y": safe_float(std_50, 2),
                "zscore_50y": safe_float(z_50, 2),
                "percentile_50y": safe_float(pct_50, 1),
                "signal": signal,
                "corr_12m": c_entry["corrs"]["12M"],
                "corr_10y": c_entry["corrs"]["10Y"],
                "series": [safe_float(v, 3) for v in s.values],
            }
        )

    # 5. Live Modern-Era Telemetry (VIX, VIX/VIX3M, HY OAS, 10Y-2Y)
    modern_telemetry = {
        "t10y2y": safe_float(df_50y["T10Y2Y"].dropna().iloc[-1], 2),
        "hy_oas": safe_float(df_50y["BAMLH0A0HYM2"].dropna().iloc[-1], 2),
        "vix": safe_float(df_50y["VIXCLS"].dropna().iloc[-1], 2),
        "vix_term_ratio": safe_float(df_50y["VIX_TERM_RATIO"].dropna().iloc[-1], 3),
    }

    # 6. Historical Preset Scenarios for What-If Simulator (extracted directly from real 50Y data!)
    preset_dates = [
        ("Today (Dec 2026)", df_50y.index[-1]),
        ("Dot-Com Peak (Aug 2000)", pd.Timestamp("2000-08-31")),
        ("GFC Trough Stress (Feb 2009)", pd.Timestamp("2009-02-28")),
        ("Post-COVID Liquidity Surge (Dec 2020)", pd.Timestamp("2020-12-31")),
        ("1995 Soft Landing (Jun 1995)", pd.Timestamp("1995-06-30")),
    ]
    presets = []
    for pname, pdt in preset_dates:
        # Nearest available index date
        idx_loc = df_50y.index.get_indexer([pdt], method="nearest")[0]
        row = df_50y.iloc[idx_loc]
        presets.append(
            {
                "name": pname,
                "date": df_50y.index[idx_loc].strftime("%Y-%m"),
                "values": {ind["id"]: safe_float(row[ind["id"]], 2) for ind in INDICATOR_META},
            }
        )

    # 7. OOS Strategy Backtest
    backtest = compute_oos_strategy_backtest(
        df_50y, horizon_results["12M"]["series"]["ensemble"], scores_50y
    )

    # 8. Determine Current Macro Regime Label
    latest_cyc = float(scores_50y["CYCLICAL_SCORE"].iloc[-1])
    latest_val = float(scores_50y["VALUATION_SCORE"].iloc[-1])
    latest_comp = float(scores_50y["COMPOSITE_SCORE"].iloc[-1])
    if latest_cyc >= 58 and latest_val >= 35:
        regime = {"label": "Expansion", "tone": "success"}
    elif latest_cyc >= 45 and latest_val < 35:
        regime = {"label": "Late Cycle / Rich Valuation", "tone": "warning"}
    elif latest_cyc < 40:
        regime = {"label": "Contraction Risk", "tone": "error"}
    else:
        regime = {"label": "Mid-Cycle / Neutral", "tone": "primary"}

    # Build NBER recession spans for shading
    rec_spans = []
    in_rec = False
    rec_start = None
    dates_str = df_50y.index.strftime("%Y-%m-%d").tolist()
    usrec = df_50y["USREC"].fillna(0).values
    for idx_d, r_val in enumerate(usrec):
        if r_val >= 0.5 and not in_rec:
            in_rec = True
            rec_start = idx_d
        elif r_val < 0.5 and in_rec:
            in_rec = False
            rec_spans.append([rec_start, idx_d - 1])
    if in_rec and rec_start is not None:
        rec_spans.append([rec_start, len(usrec) - 1])

    payload = {
        "metadata": meta,
        "dates": dates_str,
        "sp500": [safe_float(v, 2) for v in df_50y["SP500"].values],
        "usrec_spans": rec_spans,
        "regime": {
            **regime,
            "cyclical_score": safe_float(latest_cyc, 1),
            "valuation_score": safe_float(latest_val, 1),
            "composite_score": safe_float(latest_comp, 1),
        },
        "scores_series": {
            "cyclical": [safe_float(v, 1) for v in scores_50y["CYCLICAL_SCORE"].values],
            "valuation": [safe_float(v, 1) for v in scores_50y["VALUATION_SCORE"].values],
            "composite": [safe_float(v, 1) for v in scores_50y["COMPOSITE_SCORE"].values],
        },
        "modern_telemetry": modern_telemetry,
        "horizons": horizon_results,
        "correlations": corr_matrix,
        "indicators": indicators_export,
        "presets": presets,
        "backtest": backtest,
    }

    out_path = PROCESSED_DIR / "dashboard_payload.json"
    out_path.write_text(json.dumps(payload))
    logger.info(
        "Exported dashboard payload (%s, %.1f KB). Regime: %s (Cyclical=%.1f, Valuation=%.1f)",
        out_path,
        out_path.stat().st_size / 1024.0,
        regime["label"],
        latest_cyc,
        latest_val,
    )


if __name__ == "__main__":
    main()
