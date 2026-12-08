# S&P 500 50-Year Leading Indicators & Forecasting Dashboard

Live Dashboard (GitHub Pages): **https://jphua-agent.github.io/stock-market-leading-indicators/**

End-to-end data ingestion, zero-leakage walk-forward modeling, and interactive forecasting dashboard for the **S&P 500** covering the last **50 years (Dec 1976 – Dec 2026, 601 monthly observations)**.

## Automated Monthly Updates
A GitHub Actions workflow (`.github/workflows/monthly-dashboard-update.yml`) automatically runs on the **last calendar day of every month at 23:00 UTC** (and can also be triggered manually via `workflow_dispatch`):
1. Pulls the latest 50+ years of live data from FRED and Robert Shiller.
2. Re-runs the expanding-window walk-forward ensemble models across `3M`, `12M`, `3Y`, and `10Y` horizons.
3. Rebuilds `docs/index.html`, commits the refreshed dataset to `main`, and redeploys GitHub Pages.

## Data Sources (100% Public, No API Key Required)
- **FRED (Federal Reserve Bank of St. Louis):** 20 public CSV series covering Treasury rates & yield curve (`GS10`, `TB3MS`, `T10Y2Y`, `FEDFUNDS`), corporate credit spreads (`BAA`, `AAA`, `BAMLH0A0HYM2`), financial conditions & liquidity (`NFCI`, `M2SL`, `CPIAUCSL`), real-economy leading indicators (`PERMIT`, `ICSA`, `INDPRO`, `UMCSENT`), Federal Reserve Z.1 Household Equity Allocation (`BOGZ1FL153064486Q`), volatility (`VIXCLS`, `VXVCLS`), NBER recessions (`USREC`), and daily `SP500`.
- **Robert Shiller Online Data (`ie_data.xls`):** S&P Composite long-run history (spliced seamlessly with FRED `SP500`), dividends, earnings, Shiller CAPE ratio, and Excess CAPE Yield.

## Pipeline Architecture
1. **`pipeline/fetch_data.py`** — Downloads raw public series, enforces realistic macro publication lags (1 month for monthly Census/CPI/M2/INDPRO, 1 quarter for Z.1), splices Shiller + FRED S&P 500, and outputs `data/processed/sp500_indicators_50y.csv`.
2. **`pipeline/forecast_models.py`** — Runs strict zero-leakage expanding-window walk-forward validation (warmed up from 1955+ cycles with a full target-horizon gap so future labels never leak into training) across **4 horizons (3M, 12M, 3Y annualized, 10Y annualized)** using an ensemble of:
   - Regularized Ridge Regression (`RidgeCV`)
   - Shallow Regularized Random Forest (`max_depth=2`)
   - Rapach–Strauss–Zhou (2010) Univariate Forecast Combination
   Outputs `data/processed/dashboard_payload.json` with empirical prediction cones, feature attributions, Spearman correlation heatmap, and a 48-year OOS regime-tilted backtest.
3. **`pipeline/build_dashboard.py`** — Builds the self-contained interactive dashboard at `docs/index.html` (with built-in dark/light theme toggle for GitHub Pages).

## Quickstart
```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 1. Fetch 50+ years of live data
.venv/bin/python pipeline/fetch_data.py

# 2. Run walk-forward models & analytics
.venv/bin/python pipeline/forecast_models.py

# 3. Build self-contained dashboard HTML for GitHub Pages
.venv/bin/python pipeline/build_dashboard.py --mode pages --output docs/index.html
```
Open `docs/index.html` in any modern browser.
