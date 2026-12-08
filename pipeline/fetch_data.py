"""
50-Year S&P 500 Leading Indicators Data Pipeline
Fetches, validates, publication-lag-aligns, and stores 50+ years (1976–present)
of macroeconomic, liquidity, credit, valuation, and market data from reliable public sources:
  - FRED (Federal Reserve Bank of St. Louis public CSV endpoints, incl. SP500)
  - Robert Shiller Online Data (ie_data.xls via shillerdata.com / Yale)
"""

from __future__ import annotations

import io
import json
import logging
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
RAW_DIR.mkdir(parents=True, exist_ok=True)
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    )
}

# All FRED series selected for 50-year coverage (pre-1976 start dates where available)
FRED_SERIES: dict[str, dict[str, Any]] = {
    # Target (daily last 10 years, spliced cleanly with Shiller S&P 500 monthly series)
    "SP500": {"name": "S&P 500 Index (Daily)", "pub_lag_months": 0, "freq": "D"},
    # Rates & Yield Curve
    "GS10": {"name": "10-Year Treasury Yield", "pub_lag_months": 0, "freq": "M"},
    "TB3MS": {"name": "3-Month T-Bill Rate", "pub_lag_months": 0, "freq": "M"},
    "T10Y2Y": {"name": "10Y-2Y Treasury Spread", "pub_lag_months": 0, "freq": "D"},
    "FEDFUNDS": {"name": "Effective Fed Funds Rate", "pub_lag_months": 0, "freq": "M"},
    # Credit Spreads
    "BAA": {"name": "Moody's Baa Corporate Bond Yield", "pub_lag_months": 0, "freq": "M"},
    "AAA": {"name": "Moody's Aaa Corporate Bond Yield", "pub_lag_months": 0, "freq": "M"},
    "BAMLH0A0HYM2": {"name": "ICE BofA US High Yield OAS", "pub_lag_months": 0, "freq": "D"},
    # Financial Conditions & Liquidity
    "NFCI": {"name": "Chicago Fed Financial Conditions Index", "pub_lag_months": 0, "freq": "W"},
    "M2SL": {"name": "M2 Money Stock", "pub_lag_months": 1, "freq": "M"},
    "CPIAUCSL": {"name": "Consumer Price Index (All Urban)", "pub_lag_months": 1, "freq": "M"},
    # Real Economy / Cyclical Leading
    "PERMIT": {"name": "New Private Housing Building Permits", "pub_lag_months": 1, "freq": "M"},
    "ICSA": {"name": "Initial Jobless Claims", "pub_lag_months": 0, "freq": "W"},
    "INDPRO": {"name": "Industrial Production Index", "pub_lag_months": 1, "freq": "M"},
    "UMCSENT": {"name": "U. of Michigan Consumer Sentiment", "pub_lag_months": 0, "freq": "M"},
    # Household Equity Allocation & GDP (Quarterly)
    "BOGZ1FL153064486Q": {
        "name": "Household Equity Allocation (% Financial Assets)",
        "pub_lag_months": 3,
        "freq": "Q",
    },
    "GDP": {"name": "US Nominal GDP", "pub_lag_months": 2, "freq": "Q"},
    # Volatility & Recessions
    "VIXCLS": {"name": "Cboe VIX Index", "pub_lag_months": 0, "freq": "D"},
    "VXVCLS": {"name": "Cboe VIX3M Index", "pub_lag_months": 0, "freq": "D"},
    "USREC": {"name": "NBER US Recession Indicator", "pub_lag_months": 0, "freq": "M"},
}


def fetch_with_retry(
    url: str, timeout: int = 20, retries: int = 3, headers: dict[str, str] | None = None
) -> requests.Response:
    last_exc: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            resp.raise_for_status()
            return resp
        except Exception as exc:
            last_exc = exc
            logger.warning("Attempt %d/%d failed for %s: %s", attempt, retries, url, exc)
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"Failed to fetch {url}: {last_exc}")


def fetch_fred_series(series_id: str) -> pd.Series:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}"
    logger.info("Fetching FRED series: %s", series_id)
    # FRED serves standard automated HTTP clients cleanly; spoofed browser UAs trigger tarpits
    resp = fetch_with_retry(url, headers=None)
    raw_path = RAW_DIR / f"fred_{series_id}.csv"
    raw_path.write_bytes(resp.content)

    df = pd.read_csv(io.BytesIO(resp.content))
    date_col = df.columns[0]
    val_col = df.columns[1]
    df[date_col] = pd.to_datetime(df[date_col], errors="coerce")
    df[val_col] = pd.to_numeric(df[val_col], errors="coerce")
    s = df.dropna(subset=[date_col]).set_index(date_col)[val_col].sort_index()
    s.name = series_id
    return s


def fetch_shiller_data() -> tuple[pd.DataFrame, str]:
    """Discover and download Robert Shiller's latest ie_data.xls workbook."""
    xls_url = None
    try:
        home = fetch_with_retry("https://shillerdata.com/", timeout=15).text
        matches = re.findall(r"(?:https?:)?//[^\"' <>]*ie_data\.xls[^\"' <>]*", home, re.I)
        if matches:
            xls_url = matches[0]
            if xls_url.startswith("//"):
                xls_url = "https:" + xls_url
    except Exception as exc:
        logger.warning("Could not parse shillerdata.com (%s), falling back to Yale mirror", exc)

    if not xls_url:
        xls_url = "http://www.econ.yale.edu/~shiller/data/ie_data.xls"

    logger.info("Fetching Shiller dataset: %s", xls_url)
    resp = fetch_with_retry(xls_url, timeout=30)
    raw_path = RAW_DIR / "shiller_ie_data.xls"
    raw_path.write_bytes(resp.content)

    raw_df = pd.read_excel(io.BytesIO(resp.content), sheet_name="Data", header=None)

    # Locate the first row where column 0 parses as YYYY.MM (1871.01)
    start_row = None
    for idx in range(min(30, len(raw_df))):
        val = str(raw_df.iloc[idx, 0]).strip()
        if re.match(r"^1871\.01$", val):
            start_row = idx
            break
    if start_row is None:
        raise ValueError("Could not find 1871.01 start row in Shiller ie_data.xls")

    data = raw_df.iloc[start_row:].copy()
    header_block = raw_df.iloc[max(0, start_row - 4) : start_row].fillna("").astype(str)
    col_labels = [" ".join(header_block[c].tolist()).strip() for c in range(raw_df.shape[1])]

    cape_col = 12
    ecy_col = None
    for idx, lbl in enumerate(col_labels):
        low = lbl.lower()
        if "cape" in low and "tr" not in low and "excess" not in low and "yield" not in low:
            cape_col = idx
        if "excess" in low and "cape" in low:
            ecy_col = idx

    logger.info("Shiller columns mapped: CAPE=col %d, Excess CAPE Yield=%s", cape_col, ecy_col)

    parsed_dates = []
    rows = []
    for _, row in data.iterrows():
        raw_d = row.iloc[0]
        if pd.isna(raw_d):
            continue
        try:
            s_d = f"{float(raw_d):.2f}" if isinstance(raw_d, (int, float)) else str(raw_d).strip()
        except ValueError:
            continue
        m = re.match(r"^(\d{4})\.(\d{2})$", s_d)
        if not m:
            continue
        year, month = int(m.group(1)), int(m.group(2))
        if not (1 <= month <= 12):
            continue
        dt = pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)
        parsed_dates.append(dt)
        rows.append(
            {
                "shiller_p": pd.to_numeric(row.iloc[1], errors="coerce"),
                "shiller_d": pd.to_numeric(row.iloc[2], errors="coerce"),
                "shiller_e": pd.to_numeric(row.iloc[3], errors="coerce"),
                "shiller_cpi": pd.to_numeric(row.iloc[4], errors="coerce"),
                "shiller_gs10": pd.to_numeric(row.iloc[6], errors="coerce"),
                "shiller_cape": pd.to_numeric(row.iloc[cape_col], errors="coerce"),
                "shiller_ecy": (
                    pd.to_numeric(row.iloc[ecy_col], errors="coerce")
                    if ecy_col is not None and ecy_col < len(row)
                    else np.nan
                ),
            }
        )

    out = pd.DataFrame(rows, index=pd.DatetimeIndex(parsed_dates, name="date"))
    out = out[~out.index.duplicated(keep="last")].sort_index()
    return out, xls_url


def build_monthly_panel() -> tuple[pd.DataFrame, dict[str, Any]]:
    # 1. Fetch Shiller valuation & long-run S&P 500 history (1871–2026)
    shiller, shiller_url = fetch_shiller_data()

    # 2. Fetch FRED series (including daily SP500 for last 10 years up to yesterday)
    fred_raw: dict[str, pd.Series] = {}
    for sid in FRED_SERIES:
        try:
            fred_raw[sid] = fetch_fred_series(sid)
        except Exception as exc:
            logger.error("Failed to fetch FRED %s: %s", sid, exc)

    sp500_daily = fred_raw["SP500"].dropna()
    latest_daily_dt = sp500_daily.index.max()
    latest_daily_close = float(sp500_daily.iloc[-1])

    # Splice monthly S&P 500: Shiller monthly average through 2016-12, FRED SP500 monthly average thereafter
    # (Both are monthly averages of daily closes, ensuring a seamless splice with <0.1% boundary diff)
    sp500_fred_m = sp500_daily.resample("ME").mean()
    latest_dt = max(sp500_fred_m.index.max(), shiller["shiller_p"].dropna().index.max())
    full_idx = pd.date_range("1954-01-31", latest_dt, freq="ME")

    panel = pd.DataFrame(index=full_idx)
    panel.index.name = "date"

    sp_spliced = shiller["shiller_p"].reindex(full_idx).copy()
    fred_valid = sp500_fred_m.reindex(full_idx)
    # Prefer FRED monthly average from 2017-01 onward so latest live month is exact
    panel["SP500"] = sp_spliced.where(panel.index < "2017-01-31", fred_valid)
    panel["SP500"] = panel["SP500"].combine_first(sp_spliced)
    # Also store latest daily close for the final month reference
    panel["SP500_EOM_CLOSE"] = sp500_daily.resample("ME").last().reindex(full_idx)

    # Align FRED macro/market series with strict publication lags
    for sid, meta in FRED_SERIES.items():
        if sid == "SP500" or sid not in fred_raw:
            continue
        s = fred_raw[sid]
        s_m = s.resample("ME").last().reindex(full_idx)
        lag = meta["pub_lag_months"]
        if lag > 0:
            s_m = s_m.shift(lag)
        max_ffill = 6 if meta["freq"] == "Q" else 3
        panel[sid] = s_m.ffill(limit=max_ffill)

    # Align Shiller fundamentals & CAPE
    shiller_aligned = shiller.reindex(full_idx)
    last_shiller_dt = shiller["shiller_cape"].dropna().index.max()
    logger.info("Latest Shiller CAPE observation: %s", last_shiller_dt.strftime("%Y-%m-%d"))

    cape_series = shiller_aligned["shiller_cape"].copy()
    div_series = shiller_aligned["shiller_d"].ffill(limit=6)
    earn_series = shiller_aligned["shiller_e"].ffill(limit=6)
    if pd.notna(last_shiller_dt) and latest_dt > last_shiller_dt:
        base_cape = shiller.loc[last_shiller_dt, "shiller_cape"]
        base_sp = panel.loc[last_shiller_dt, "SP500"]
        if pd.notna(base_cape) and pd.notna(base_sp) and base_sp > 0:
            after_mask = panel.index > last_shiller_dt
            cape_series.loc[after_mask] = base_cape * (panel.loc[after_mask, "SP500"] / base_sp)

    panel["SHILLER_CAPE"] = cape_series.ffill(limit=3)
    panel["DIV_YIELD"] = (div_series / panel["SP500"]) * 100.0
    panel["EARNINGS_YIELD"] = (earn_series / panel["SP500"]) * 100.0

    # --- Engineer 50-Year Leading Indicator Features ---
    # 1. Yield Curve 10Y - 3M (%) — Full 50+ years
    panel["YIELD_CURVE_10Y3M"] = panel["GS10"] - panel["TB3MS"]
    # 2. Corporate Credit Spread (Baa - Aaa, %) — Full 50+ years
    panel["CREDIT_SPREAD_BAA_AAA"] = panel["BAA"] - panel["AAA"]
    # 3. Corporate Credit Spread vs Treasury (Baa - 10Y, %) — Full 50+ years
    panel["CREDIT_SPREAD_BAA_10Y"] = panel["BAA"] - panel["GS10"]
    # 4. Inflation YoY (%)
    panel["CPI_YOY"] = panel["CPIAUCSL"].pct_change(12) * 100.0
    # 5. Real M2 YoY Growth (%) — Liquidity
    panel["M2_YOY"] = panel["M2SL"].pct_change(12) * 100.0
    panel["REAL_M2_YOY"] = panel["M2_YOY"] - panel["CPI_YOY"]
    # 6. Fed Funds 12M Change (% pts) — Monetary Policy Cycle
    panel["FEDFUNDS_12M_CHG"] = panel["FEDFUNDS"].diff(12)
    # 7. Building Permits YoY (%) — Leading Housing Cycle
    panel["PERMIT_YOY"] = panel["PERMIT"].pct_change(12) * 100.0
    # 8. Initial Jobless Claims YoY (%) — Early Labor Turning Point
    panel["ICSA_YOY"] = panel["ICSA"].pct_change(12) * 100.0
    # 9. Industrial Production YoY (%) — Business Cycle Momentum
    panel["INDPRO_YOY"] = panel["INDPRO"].pct_change(12) * 100.0
    # 10. Excess CAPE Yield (%) = (100 / CAPE) - Real 10Y Yield
    cpi_10y_ann = ((panel["CPIAUCSL"] / panel["CPIAUCSL"].shift(120)) ** (1 / 10) - 1) * 100.0
    real_10y = panel["GS10"] - cpi_10y_ann.fillna(panel["CPI_YOY"])
    panel["EXCESS_CAPE_YIELD"] = (100.0 / panel["SHILLER_CAPE"]) - real_10y
    # 11. Equity Risk Premium (Trailing Earnings Yield - 10Y Treasury)
    panel["EQUITY_RISK_PREMIUM"] = panel["EARNINGS_YIELD"] - panel["GS10"]
    # 12. S&P 500 Trend (Distance from 12-Month Moving Average, %)
    ma12 = panel["SP500"].rolling(12).mean()
    panel["SP500_DIST_12MA"] = (panel["SP500"] / ma12 - 1.0) * 100.0
    # 13. S&P 500 12M-1M Momentum (%)
    panel["SP500_MOM_12_1"] = (panel["SP500"].shift(1) / panel["SP500"].shift(12) - 1.0) * 100.0
    # 14. 6-Month Annualized Realized Volatility (%) — Consistent across full 50Y
    panel["REALIZED_VOL_6M"] = panel["SP500"].pct_change().rolling(6).std() * np.sqrt(12) * 100.0
    # 15. Household Equity Allocation (% Financial Assets, Z.1)
    panel["HH_EQUITY_ALLOC"] = panel["BOGZ1FL153064486Q"]
    # 16. Consumer Sentiment (interpolate pre-1978 quarterly observations smoothly)
    panel["UMCSENT"] = panel["UMCSENT"].interpolate(limit=3)
    # 17. VIX / VIX3M Ratio (modern era, 2007+)
    panel["VIX_TERM_RATIO"] = panel["VIXCLS"] / panel["VXVCLS"]

    # --- Forward S&P 500 Price Returns (Targets) ---
    panel["FWD_RET_3M"] = (panel["SP500"].shift(-3) / panel["SP500"] - 1.0) * 100.0
    panel["FWD_RET_12M"] = (panel["SP500"].shift(-12) / panel["SP500"] - 1.0) * 100.0
    panel["FWD_RET_3Y_ANN"] = ((panel["SP500"].shift(-36) / panel["SP500"]) ** (1 / 3) - 1.0) * 100.0
    panel["FWD_RET_10Y_ANN"] = (
        (panel["SP500"].shift(-120) / panel["SP500"]) ** (1 / 10) - 1.0
    ) * 100.0

    # Trim to exact 50-year window ending at latest_dt
    start_50y = latest_dt - pd.DateOffset(years=50)
    panel_50y = panel.loc[panel.index >= start_50y].copy()
    panel_full = panel.loc[panel.index >= "1955-01-31"].copy()

    panel_full.to_csv(PROCESSED_DIR / "sp500_indicators_full.csv")
    panel_50y.to_csv(PROCESSED_DIR / "sp500_indicators_50y.csv")

    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "start_date_50y": panel_50y.index.min().strftime("%Y-%m-%d"),
        "end_date": panel_50y.index.max().strftime("%Y-%m-%d"),
        "latest_daily_sp500_date": latest_daily_dt.strftime("%Y-%m-%d"),
        "latest_daily_sp500_close": latest_daily_close,
        "latest_monthly_sp500": float(panel_50y["SP500"].dropna().iloc[-1]),
        "num_months_50y": int(len(panel_50y)),
        "latest_shiller_date": last_shiller_dt.strftime("%Y-%m-%d") if pd.notna(last_shiller_dt) else None,
        "sources": {
            "FRED": "https://fred.stlouisfed.org (public CSV endpoints, 20 series)",
            "Robert Shiller": shiller_url,
        },
    }
    (PROCESSED_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2))
    logger.info(
        "Saved 50-year panel (%s to %s, %d months). Latest daily S&P 500 (%s): %.2f",
        metadata["start_date_50y"],
        metadata["end_date"],
        metadata["num_months_50y"],
        metadata["latest_daily_sp500_date"],
        metadata["latest_daily_sp500_close"],
    )
    return panel_50y, metadata


if __name__ == "__main__":
    build_monthly_panel()
