"""
Builds the self-contained interactive S&P 500 50-Year Forecasting Dashboard HTML.

Reads `data/processed/dashboard_payload.json` and writes:
  - `dashboard/index.html` (standalone single-file web dashboard in the repo)
  - Optional `--output <path>` to update an additional target HTML path.
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

ROOT_DIR = Path(__file__).resolve().parent.parent
PAYLOAD_PATH = ROOT_DIR / "data" / "processed" / "dashboard_payload.json"
DEFAULT_OUTPUT = ROOT_DIR / "docs" / "index.html"

PAGES_HEAD_ASSETS = """  <script src="https://cdn.tailwindcss.com"></script>
  <style>
    :root {
      --background: #0b1120;
      --content: #0f172a;
      --card: #111827;
      --sidebar: #0f172a;
      --border: #1f2937;
      --card-border: #1f2937;
      --foreground: #f1f5f9;
      --muted-foreground: #94a3b8;
      --primary: #3b82f6;
      --primary-foreground: #ffffff;
      --secondary: #1e293b;
      --secondary-foreground: #e2e8f0;
      --success: #22c55e;
      --warning: #f59e0b;
      --error: #ef4444;
      --chart-1: #38bdf8;
      --chart-2: #10b981;
      --chart-3: #f59e0b;
      --chart-4: #a78bfa;
      --chart-5: #f472b6;
      --chart-6: #fb7185;
    }
    html.light {
      --background: #f8fafc;
      --content: #ffffff;
      --card: #ffffff;
      --sidebar: #f1f5f9;
      --border: #e2e8f0;
      --card-border: #e2e8f0;
      --foreground: #0f172a;
      --muted-foreground: #475569;
      --primary: #2563eb;
      --primary-foreground: #ffffff;
      --secondary: #f1f5f9;
      --secondary-foreground: #0f172a;
      --success: #16a34a;
      --warning: #d97706;
      --error: #dc2626;
      --chart-1: #2563eb;
      --chart-2: #059669;
      --chart-3: #d97706;
      --chart-4: #7c3aed;
      --chart-5: #db2777;
      --chart-6: #e11d48;
    }
    body { font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-size: 14px; }
  </style>"""

ARTIFACT_HEAD_ASSETS = """  <script src="https://www.gstatic.com/antigravity/web/dev/tailwindcss.min.js"></script>"""

PAGES_THEME_TOGGLE_BTN = """<button id="theme-toggle-btn" class="px-2.5 py-1 rounded-md bg-[var(--background)] border border-[var(--border)] hover:border-[var(--primary)] text-[var(--foreground)] cursor-pointer transition" title="Toggle light/dark theme">Light / Dark</button>"""

HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>S&amp;P 500 50-Year Leading Indicators &amp; Forecasting Dashboard</title>
__HEAD_ASSETS__
  <style>
    * { box-sizing: border-box; }
    .tabular-nums { font-variant-numeric: tabular-nums; }
    .chart-wrap { position: relative; width: 100%; }
    .chart-tooltip {
      position: absolute;
      pointer-events: none;
      z-index: 30;
      min-width: 175px;
      border-radius: 8px;
      padding: 8px 10px;
      font-size: 12px;
      line-height: 1.45;
      background: var(--card);
      color: var(--foreground);
      border: 1px solid var(--border);
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.22);
      display: none;
    }
    input[type="range"] {
      accent-color: var(--primary);
    }
  </style>
</head>
<body class="bg-[var(--background)] text-[var(--foreground)] antialiased m-0 p-0">
  <div class="max-w-7xl mx-auto px-3 sm:px-5 py-4 space-y-4 min-w-0">

    <!-- Header -->
    <header class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 flex flex-col gap-3">
      <div class="flex flex-col md:flex-row md:items-center md:justify-between gap-2">
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-2">
            <h1 class="text-lg sm:text-xl font-semibold tracking-tight">S&amp;P 500 Leading Indicators &amp; Forecasting Dashboard</h1>
            <span id="regime-badge" class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border"></span>
          </div>
          <p id="header-subtitle" class="text-xs text-[var(--muted-foreground)] mt-1"></p>
        </div>
        <div class="flex items-center gap-2 text-xs text-[var(--muted-foreground)] shrink-0">
          <span class="px-2.5 py-1 rounded-md bg-[var(--background)] border border-[var(--border)] tabular-nums" id="data-span-pill">50-Year Window</span>
          __THEME_TOGGLE__
        </div>
      </div>

      <!-- Tab Navigation -->
      <nav class="flex items-center gap-1.5 overflow-x-auto whitespace-nowrap pt-2 border-t border-[var(--border)]" role="tablist">
        <button data-tab="forecast" class="tab-btn px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer">Forecast &amp; Trajectory</button>
        <button data-tab="indicators" class="tab-btn px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer">50Y Indicator Explorer</button>
        <button data-tab="validation" class="tab-btn px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer">Correlations &amp; Validation</button>
        <button data-tab="simulator" class="tab-btn px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer">Macro Stress Test</button>
      </nav>
    </header>

    <!-- Top KPI Strip -->
    <section class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3" id="kpi-strip"></section>

    <!-- TAB 1: FORECAST & TRAJECTORY -->
    <main id="tab-forecast" class="tab-panel space-y-4">
      <!-- Controls -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-xs text-[var(--muted-foreground)] font-medium">Horizon:</span>
          <div class="inline-flex rounded-lg border border-[var(--border)] bg-[var(--background)] p-0.5 gap-0.5" id="horizon-switcher">
            <button data-h="3M" class="h-btn px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer">3M</button>
            <button data-h="12M" class="h-btn px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer">12M</button>
            <button data-h="3Y" class="h-btn px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer">3Y Ann.</button>
            <button data-h="10Y" class="h-btn px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer">10Y Ann.</button>
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-3">
          <div class="flex items-center gap-1.5">
            <span class="text-xs text-[var(--muted-foreground)] font-medium">History:</span>
            <div class="inline-flex rounded-lg border border-[var(--border)] bg-[var(--background)] p-0.5 gap-0.5" id="zoom-switcher">
              <button data-z="120" class="z-btn px-2 py-1 rounded-md text-xs font-medium cursor-pointer">10Y</button>
              <button data-z="300" class="z-btn px-2 py-1 rounded-md text-xs font-medium cursor-pointer">25Y</button>
              <button data-z="601" class="z-btn px-2 py-1 rounded-md text-xs font-medium cursor-pointer">50Y</button>
            </div>
          </div>
          <label class="inline-flex items-center gap-1.5 text-xs text-[var(--muted-foreground)] cursor-pointer select-none">
            <input type="checkbox" id="log-scale-toggle" checked class="rounded" />
            Log Scale
          </label>
        </div>
      </div>

      <!-- Chart 1: 50Y S&P 500 + Forward Forecast Fan -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-2">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold" id="fan-chart-title">S&amp;P 500 Historical Trajectory &amp; Forward Forecast Cone</h2>
            <p class="text-xs text-[var(--muted-foreground)]">Shaded gray bands mark NBER recessions; forward cone displays median ensemble forecast with empirical 50% and 80% OOS error intervals.</p>
          </div>
          <div class="flex flex-wrap items-center gap-3 text-xs text-[var(--muted-foreground)]">
            <span class="inline-flex items-center gap-1"><span class="w-2.5 h-0.5 inline-block" style="background:var(--chart-1)"></span>S&amp;P 500</span>
            <span class="inline-flex items-center gap-1"><span class="w-2.5 h-0.5 inline-block" style="background:var(--chart-2)"></span>Forecast Median</span>
            <span class="inline-flex items-center gap-1"><span class="w-2.5 h-2.5 rounded-sm inline-block opacity-30" style="background:var(--chart-2)"></span>50% / 80% Cone</span>
          </div>
        </div>
        <div class="chart-wrap">
          <canvas id="fan-canvas" class="w-full block" style="height:310px"></canvas>
          <div id="fan-tooltip" class="chart-tooltip"></div>
        </div>
      </div>

      <!-- Chart 2: Walk-Forward OOS Predicted vs Actual -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-2">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold" id="oos-chart-title">Walk-Forward Out-of-Sample Predicted vs. Realized Returns</h2>
            <p class="text-xs text-[var(--muted-foreground)]">Strict zero-leakage expanding window: every historical forecast was trained only on fully realized targets prior to that date.</p>
          </div>
          <div id="oos-chart-badges" class="flex flex-wrap items-center gap-2 text-xs tabular-nums"></div>
        </div>
        <div class="chart-wrap">
          <canvas id="oos-canvas" class="w-full block" style="height:260px"></canvas>
          <div id="oos-tooltip" class="chart-tooltip"></div>
        </div>
      </div>

      <!-- Attribution + Model Breakdown -->
      <div class="grid grid-cols-1 lg:grid-cols-12 gap-4">
        <div class="lg:col-span-7 bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-3">
          <div>
            <h2 class="text-sm font-semibold" id="attr-title">Indicator Attribution — Drivers of Current Forecast</h2>
            <p class="text-xs text-[var(--muted-foreground)]">Standardized Ridge contribution (percentage points relative to 50-year baseline mean).</p>
          </div>
          <div id="attribution-bars" class="space-y-2"></div>
        </div>
        <div class="lg:col-span-5 bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-3">
          <div>
            <h2 class="text-sm font-semibold" id="breakdown-title">Multi-Model Consensus &amp; Price Targets</h2>
            <p class="text-xs text-[var(--muted-foreground)]">Comparison across linear, nonlinear, and forecast-combination models.</p>
          </div>
          <div id="model-breakdown" class="space-y-2.5"></div>
        </div>
      </div>
    </main>

    <!-- TAB 2: 50Y INDICATOR EXPLORER -->
    <main id="tab-indicators" class="tab-panel hidden space-y-4">
      <!-- Live Modern Telemetry Strip -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-3 flex flex-wrap items-center justify-between gap-3">
        <span class="text-xs font-medium text-[var(--muted-foreground)]">Modern High-Frequency Telemetry (FRED Latest):</span>
        <div id="modern-telemetry" class="flex flex-wrap items-center gap-2 text-xs tabular-nums"></div>
      </div>

      <!-- Selected Indicator 50Y Chart -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-2">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold" id="ind-chart-title">Shiller CAPE Ratio — 50-Year History</h2>
            <p class="text-xs text-[var(--muted-foreground)]" id="ind-chart-desc"></p>
          </div>
          <div class="flex items-center gap-2 text-xs">
            <label class="text-[var(--muted-foreground)]" for="ind-overlay-select">Overlay:</label>
            <select id="ind-overlay-select" class="bg-[var(--background)] border border-[var(--border)] rounded-md px-2 py-1 text-xs text-[var(--foreground)]">
              <option value="none">None</option>
              <option value="12M">Fwd 12M S&amp;P Return</option>
              <option value="10Y" selected>Fwd 10Y Ann. S&amp;P Return</option>
            </select>
          </div>
        </div>
        <div class="chart-wrap">
          <canvas id="ind-canvas" class="w-full block" style="height:280px"></canvas>
          <div id="ind-tooltip" class="chart-tooltip"></div>
        </div>
      </div>

      <!-- Category Filters + Scorecard Table -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2 class="text-sm font-semibold">50-Year Leading Indicator Scorecard <span class="text-xs font-normal text-[var(--muted-foreground)]">(click any row to inspect above)</span></h2>
          <div id="cat-filters" class="flex flex-wrap items-center gap-1"></div>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse min-w-[740px]">
            <thead>
              <tr class="border-b border-[var(--border)] text-[var(--muted-foreground)] text-left">
                <th class="py-2 pr-3 font-medium">Indicator</th>
                <th class="py-2 px-2 font-medium">Category</th>
                <th class="py-2 px-2 font-medium text-right">Current</th>
                <th class="py-2 px-2 font-medium text-right">12M &Delta;</th>
                <th class="py-2 px-2 font-medium">50Y Percentile</th>
                <th class="py-2 px-2 font-medium text-right">Z-Score</th>
                <th class="py-2 px-2 font-medium text-right">12M r</th>
                <th class="py-2 px-2 font-medium text-right">10Y r</th>
                <th class="py-2 pl-2 font-medium text-right">Signal</th>
              </tr>
            </thead>
            <tbody id="scorecard-tbody" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>
    </main>

    <!-- TAB 3: CORRELATIONS & VALIDATION -->
    <main id="tab-validation" class="tab-panel hidden space-y-4">
      <!-- Lead-Lag Correlation Heatmap -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-3">
        <div>
          <h2 class="text-sm font-semibold">50-Year Lead-Lag Spearman Correlation Heatmap (1976–2026)</h2>
          <p class="text-xs text-[var(--muted-foreground)]">Spearman rank correlation between each leading indicator at month <em>t</em> and subsequent S&amp;P 500 returns across 3M, 12M, 3Y, and 10Y horizons.</p>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse min-w-[580px]">
            <thead>
              <tr class="border-b border-[var(--border)] text-[var(--muted-foreground)] text-left">
                <th class="py-2 pr-3 font-medium">Leading Indicator</th>
                <th class="py-2 px-2 font-medium">Category</th>
                <th class="py-2 px-2 font-medium text-center">3M Fwd</th>
                <th class="py-2 px-2 font-medium text-center">12M Fwd</th>
                <th class="py-2 px-2 font-medium text-center">3Y Ann.</th>
                <th class="py-2 px-2 font-medium text-center">10Y Ann.</th>
              </tr>
            </thead>
            <tbody id="heatmap-tbody" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>

      <!-- Walk-Forward Model Validation Table -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-3">
        <div>
          <h2 class="text-sm font-semibold">Walk-Forward Out-of-Sample Validation Summary</h2>
          <p class="text-xs text-[var(--muted-foreground)]">Models are warmed up on 1955–1976 cycles and evaluated strictly out-of-sample across 1976–2026 with a full target-horizon gap (no overlapping label leakage) and realistic macro publication lags.</p>
        </div>
        <div class="overflow-x-auto">
          <table class="w-full text-xs border-collapse min-w-[660px]">
            <thead>
              <tr class="border-b border-[var(--border)] text-[var(--muted-foreground)] text-left">
                <th class="py-2 pr-3 font-medium">Horizon</th>
                <th class="py-2 px-2 font-medium">Model</th>
                <th class="py-2 px-2 font-medium text-right">OOS Months</th>
                <th class="py-2 px-2 font-medium text-right">Spearman IC</th>
                <th class="py-2 px-2 font-medium text-right">Hit Rate</th>
                <th class="py-2 px-2 font-medium text-right">RMSE</th>
                <th class="py-2 pl-2 font-medium text-right">OOS R&sup2;</th>
              </tr>
            </thead>
            <tbody id="validation-tbody" class="divide-y divide-[var(--border)]"></tbody>
          </table>
        </div>
      </div>

      <!-- OOS Backtest -->
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-3">
        <div class="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold">Out-of-Sample Regime-Tilted Allocation vs. Buy &amp; Hold (Log Growth of $100)</h2>
            <p class="text-xs text-[var(--muted-foreground)]">Dynamic equity weight (100% / 75% / 40% S&amp;P 500 + 3M T-Bill) driven strictly by walk-forward 12M ensemble forecast and Cyclical Leading Score.</p>
          </div>
          <div class="flex items-center gap-3 text-xs text-[var(--muted-foreground)]">
            <span class="inline-flex items-center gap-1"><span class="w-2.5 h-0.5 inline-block" style="background:var(--chart-2)"></span>Regime-Tilted Strategy</span>
            <span class="inline-flex items-center gap-1"><span class="w-2.5 h-0.5 inline-block" style="background:var(--chart-1)"></span>S&amp;P 500 Buy &amp; Hold</span>
          </div>
        </div>
        <div id="bt-kpis" class="grid grid-cols-2 lg:grid-cols-4 gap-2.5"></div>
        <div class="chart-wrap">
          <canvas id="bt-canvas" class="w-full block" style="height:260px"></canvas>
          <div id="bt-tooltip" class="chart-tooltip"></div>
        </div>
      </div>
    </main>

    <!-- TAB 4: MACRO STRESS TEST (WHAT-IF SIMULATOR) -->
    <main id="tab-simulator" class="tab-panel hidden space-y-4">
      <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-4 space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 class="text-sm font-semibold">Interactive Macro &amp; Valuation Stress Test</h2>
            <p class="text-xs text-[var(--muted-foreground)]">Adjust leading indicators or load historical regimes to simulate expected S&amp;P 500 returns across all 4 horizons using the trained standardized Ridge models.</p>
          </div>
          <div id="preset-buttons" class="flex flex-wrap items-center gap-1.5"></div>
        </div>

        <div class="grid grid-cols-1 lg:grid-cols-12 gap-4 pt-2">
          <!-- Sliders -->
          <div class="lg:col-span-6 space-y-2.5" id="sim-sliders"></div>

          <!-- Simulated Output -->
          <div class="lg:col-span-6 space-y-3">
            <div class="grid grid-cols-2 gap-2.5" id="sim-cards"></div>
            <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-3 space-y-1.5">
              <div class="flex items-center justify-between">
                <span class="text-xs font-semibold">Simulated Return &amp; 80% Confidence Interval</span>
                <span class="text-xs text-[var(--muted-foreground)]">vs. Current Dec 2026 Baseline</span>
              </div>
              <canvas id="sim-canvas" class="w-full block" style="height:250px"></canvas>
            </div>
          </div>
        </div>
      </div>
    </main>

    <footer class="text-xs text-[var(--muted-foreground)] flex flex-wrap items-center justify-between gap-2 px-1 pb-2">
      <span>Sources: FRED (St. Louis Fed — 20 public series) &amp; Robert Shiller Online Data (ie_data.xls). For quantitative research &amp; educational analysis only; not investment advice.</span>
      <span id="footer-updated" class="tabular-nums"></span>
    </footer>
  </div>

<script>
const DATA = __DASHBOARD_PAYLOAD__;

const state = {
  activeTab: 'forecast',
  horizon: '12M',
  zoomMonths: 601,
  logScale: true,
  selectedIndicator: 'SHILLER_CAPE',
  indOverlay: '10Y',
  catFilter: 'All',
  simValues: {}
};

// Initialize simulator values to today's live readings
DATA.indicators.forEach(ind => { state.simValues[ind.id] = ind.current; });

// Theme color helper synced to semantic CSS variables
function getThemeColors() {
  const cs = getComputedStyle(document.documentElement);
  const v = (name, fallback) => {
    const val = cs.getPropertyValue(name).trim();
    return val || fallback;
  };
  return {
    bg: v('--background', '#0f172a'),
    card: v('--card', '#1e293b'),
    border: v('--border', '#334155'),
    fg: v('--foreground', '#f8fafc'),
    muted: v('--muted-foreground', '#94a3b8'),
    primary: v('--primary', '#3b82f6'),
    success: v('--success', '#22c55e'),
    warning: v('--warning', '#f59e0b'),
    error: v('--error', '#ef4444'),
    c1: v('--chart-1', '#3b82f6'),
    c2: v('--chart-2', '#10b981'),
    c3: v('--chart-3', '#f59e0b'),
    c4: v('--chart-4', '#8b5cf6'),
    c5: v('--chart-5', '#ec4899'),
    isLight: document.documentElement.classList.contains('light')
  };
}

function fmtSigned(v, dec = 1, suffix = '%') {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return (v >= 0 ? '+' : '') + v.toFixed(dec) + suffix;
}

function fmtNum(v, dec = 2) {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return v.toLocaleString(undefined, { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

function impliedPrice(basePrice, retPct, months, annualized) {
  if (annualized) {
    const yrs = months / 12;
    return basePrice * Math.pow(1 + retPct / 100, yrs);
  }
  return basePrice * (1 + retPct / 100);
}

function setupCanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  const w = Math.max(300, Math.floor(rect.width));
  const h = Math.max(180, Math.floor(rect.height));
  if (canvas.width !== w * dpr || canvas.height !== h * dpr) {
    canvas.width = w * dpr;
    canvas.height = h * dpr;
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  return { ctx, w, h };
}

function withAlpha(color, alpha) {
  const pct = Math.round(alpha * 100);
  if (typeof CSS !== 'undefined' && CSS.supports && CSS.supports('color', `color-mix(in srgb, ${color} ${pct}%, transparent)`)) {
    return `color-mix(in srgb, ${color} ${pct}%, transparent)`;
  }
  if (color.startsWith('#') && color.length === 7) {
    const r = parseInt(color.slice(1, 3), 16);
    const g = parseInt(color.slice(3, 5), 16);
    const b = parseInt(color.slice(5, 7), 16);
    return `rgba(${r},${g},${b},${alpha})`;
  }
  if (color.startsWith('rgb(')) {
    return color.replace('rgb(', 'rgba(').replace(')', `,${alpha})`);
  }
  return color;
}

// --- HEADER & KPI STRIP ---
function renderHeaderAndKPIs() {
  const m = DATA.metadata;
  const reg = DATA.regime;
  const h12 = DATA.horizons['12M'].latest;
  const h10 = DATA.horizons['10Y'].latest;
  const basePrice = m.latest_daily_sp500_close || m.latest_monthly_sp500;

  document.getElementById('header-subtitle').textContent =
    `50-year walk-forward ensemble across 14 macro, credit, liquidity & valuation indicators (${m.start_date_50y.slice(0,7)} to ${m.end_date.slice(0,7)}).`;
  document.getElementById('data-span-pill').textContent =
    `${m.start_date_50y.slice(0,4)}–${m.end_date.slice(0,4)} • ${m.num_months_50y} mos`;
  document.getElementById('footer-updated').textContent =
    `Latest S&P 500 Close: ${m.latest_daily_sp500_date}`;

  const badge = document.getElementById('regime-badge');
  badge.textContent = reg.label;
  const toneVar = reg.tone === 'success' ? '--success' : reg.tone === 'error' ? '--error' : reg.tone === 'warning' ? '--warning' : '--primary';
  badge.style.color = `var(${toneVar})`;
  badge.style.borderColor = `var(${toneVar})`;
  badge.style.backgroundColor = 'transparent';

  const t12 = impliedPrice(basePrice, h12.ensemble, 12, false);
  const t12Lo = impliedPrice(basePrice, h12.p10, 12, false);
  const t12Hi = impliedPrice(basePrice, h12.p90, 12, false);
  const capeInd = DATA.indicators.find(x => x.id === 'SHILLER_CAPE');

  const kpis = [
    {
      label: 'S&P 500 Index (Latest Close)',
      val: fmtNum(basePrice, 2),
      sub: `As of ${m.latest_daily_sp500_date} • MTD Avg ${fmtNum(m.latest_monthly_sp500, 1)}`,
      accent: 'var(--foreground)'
    },
    {
      label: '12M Ensemble Forecast',
      val: fmtSigned(h12.ensemble, 2),
      sub: `Target ${fmtNum(t12, 0)} (80% CI: ${fmtNum(t12Lo, 0)}–${fmtNum(t12Hi, 0)})`,
      accent: h12.ensemble >= 0 ? 'var(--success)' : 'var(--error)'
    },
    {
      label: '10Y Annualized Forecast',
      val: fmtSigned(h10.ensemble, 2, '%/yr'),
      sub: `80% CI: ${fmtSigned(h10.p10, 1)} to ${fmtSigned(h10.p90, 1)} • OOS IC ${DATA.horizons['10Y'].metrics.ensemble.ic}`,
      accent: h10.ensemble >= 5 ? 'var(--success)' : h10.ensemble >= 2 ? 'var(--warning)' : 'var(--error)'
    },
    {
      label: 'Cyclical vs. Valuation Score',
      val: `${reg.cyclical_score.toFixed(0)} / ${reg.valuation_score.toFixed(0)}`,
      sub: `Cyclical Neutral (${reg.cyclical_score.toFixed(0)}) • CAPE ${capeInd ? capeInd.current.toFixed(1) + 'x' : ''}`,
      accent: 'var(--warning)'
    }
  ];

  document.getElementById('kpi-strip').innerHTML = kpis.map(k => `
    <div class="bg-[var(--card)] border border-[var(--border)] rounded-xl p-3.5 flex flex-col justify-between gap-1">
      <span class="text-xs text-[var(--muted-foreground)]">${k.label}</span>
      <span class="text-xl font-semibold tabular-nums" style="color:${k.accent}">${k.val}</span>
      <span class="text-xs text-[var(--muted-foreground)] tabular-nums">${k.sub}</span>
    </div>
  `).join('');
}

// --- CHART 1A: 50Y S&P 500 + FORECAST FAN ---
function drawFanChart(hoverX = null) {
  const canvas = document.getElementById('fan-canvas');
  const tooltip = document.getElementById('fan-tooltip');
  if (!canvas || canvas.offsetParent === null) return;

  const { ctx, w, h } = setupCanvas(canvas);
  const T = getThemeColors();
  const hObj = DATA.horizons[state.horizon];
  const latest = hObj.latest;

  const totalHist = DATA.dates.length;
  const startIdx = Math.max(0, totalHist - state.zoomMonths);
  const histDates = DATA.dates.slice(startIdx);
  const histPrices = DATA.sp500.slice(startIdx);
  const lastPrice = DATA.metadata.latest_daily_sp500_close || histPrices[histPrices.length - 1];

  // Build future projection points (steps proportional to horizon, clamped visually so cone is clear)
  const projMonths = hObj.months;
  const projSteps = Math.max(6, Math.min(36, projMonths));
  const visualProjWidthFrac = Math.min(0.24, Math.max(0.14, projMonths / (histDates.length + projMonths) * 1.4));

  const pad = { top: 20, right: 64, bottom: 30, left: 56 };
  const plotW = w - pad.left - pad.right;
  const plotH = h - pad.top - pad.bottom;
  const histW = plotW * (1 - visualProjWidthFrac);
  const projW = plotW * visualProjWidthFrac;

  const targetMed = impliedPrice(lastPrice, latest.ensemble, projMonths, hObj.annualized);
  const targetP10 = impliedPrice(lastPrice, latest.p10, projMonths, hObj.annualized);
  const targetP25 = impliedPrice(lastPrice, latest.p25, projMonths, hObj.annualized);
  const targetP75 = impliedPrice(lastPrice, latest.p75, projMonths, hObj.annualized);
  const targetP90 = impliedPrice(lastPrice, latest.p90, projMonths, hObj.annualized);

  // Y scale
  const allY = histPrices.concat([targetP10, targetP90, lastPrice]);
  let minY = Math.min(...allY) * 0.92;
  let maxY = Math.max(...allY) * 1.08;
  if (state.logScale) minY = Math.max(10, minY);

  const yMap = (val) => {
    const t = state.logScale
      ? (Math.log(Math.max(val, 1)) - Math.log(minY)) / (Math.log(maxY) - Math.log(minY))
      : (val - minY) / (maxY - minY);
    return pad.top + plotH * (1 - t);
  };
  const xHist = (idx) => pad.left + (idx / Math.max(1, histDates.length - 1)) * histW;
  const xProj = (frac) => pad.left + histW + frac * projW;

  // Grid & Y labels
  ctx.strokeStyle = withAlpha(T.border, 0.55);
  ctx.fillStyle = T.muted;
  ctx.font = '12px system-ui, sans-serif';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  const ticks = 5;
  for (let i = 0; i <= ticks; i++) {
    const frac = i / ticks;
    const val = state.logScale
      ? Math.exp(Math.log(minY) + frac * (Math.log(maxY) - Math.log(minY)))
      : minY + frac * (maxY - minY);
    const y = yMap(val);
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(w - pad.right, y);
    ctx.stroke();
    ctx.fillText(val >= 1000 ? (val / 1000).toFixed(1) + 'k' : val.toFixed(0), pad.left - 8, y);
  }

  // NBER Recession Shading
  ctx.fillStyle = T.isLight ? 'rgba(100,116,139,0.12)' : 'rgba(148,163,184,0.11)';
  DATA.usrec_spans.forEach(([s, e]) => {
    const rs = Math.max(s, startIdx) - startIdx;
    const re = Math.min(e, totalHist - 1) - startIdx;
    if (re >= 0 && rs < histDates.length && re >= rs) {
      const x1 = xHist(rs);
      const x2 = xHist(re);
      ctx.fillRect(x1, pad.top, Math.max(2, x2 - x1), plotH);
    }
  });

  // Projection Zone divider
  const xNow = xHist(histDates.length - 1);
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = withAlpha(T.muted, 0.5);
  ctx.beginPath();
  ctx.moveTo(xNow, pad.top);
  ctx.lineTo(xNow, pad.top + plotH);
  ctx.stroke();
  ctx.restore();

  // Compute smooth fan curve points
  const fanPts = [];
  for (let s = 0; s <= projSteps; s++) {
    const f = s / projSteps;
    const interp = (target) => {
      if (state.logScale) return Math.exp(Math.log(lastPrice) + f * (Math.log(Math.max(1, target)) - Math.log(lastPrice)));
      return lastPrice + f * (target - lastPrice);
    };
    fanPts.push({
      x: xProj(f),
      med: interp(targetMed),
      p10: interp(targetP10),
      p25: interp(targetP25),
      p75: interp(targetP75),
      p90: interp(targetP90),
    });
  }

  // Draw 80% cone
  ctx.beginPath();
  fanPts.forEach((p, i) => i === 0 ? ctx.moveTo(p.x, yMap(p.p90)) : ctx.lineTo(p.x, yMap(p.p90)));
  for (let i = fanPts.length - 1; i >= 0; i--) ctx.lineTo(fanPts[i].x, yMap(fanPts[i].p10));
  ctx.closePath();
  ctx.fillStyle = withAlpha(T.c2, 0.14);
  ctx.fill();

  // Draw 50% cone
  ctx.beginPath();
  fanPts.forEach((p, i) => i === 0 ? ctx.moveTo(p.x, yMap(p.p75)) : ctx.lineTo(p.x, yMap(p.p75)));
  for (let i = fanPts.length - 1; i >= 0; i--) ctx.lineTo(fanPts[i].x, yMap(fanPts[i].p25));
  ctx.closePath();
  ctx.fillStyle = withAlpha(T.c2, 0.25);
  ctx.fill();

  // Historical S&P 500 Line
  ctx.beginPath();
  ctx.strokeStyle = T.c1;
  ctx.lineWidth = 2;
  histPrices.forEach((p, i) => {
    const x = xHist(i), y = yMap(p);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // Forecast Median Line
  ctx.save();
  ctx.setLineDash([5, 3]);
  ctx.strokeStyle = T.c2;
  ctx.lineWidth = 2.2;
  ctx.beginPath();
  fanPts.forEach((p, i) => i === 0 ? ctx.moveTo(p.x, yMap(p.med)) : ctx.lineTo(p.x, yMap(p.med)));
  ctx.stroke();
  ctx.restore();

  // End-point labels on right margin
  const endPt = fanPts[fanPts.length - 1];
  ctx.textAlign = 'left';
  ctx.font = '12px system-ui, sans-serif';
  ctx.fillStyle = T.c2;
  ctx.fillText(fmtNum(targetMed, 0), endPt.x + 6, yMap(targetMed));
  ctx.fillStyle = T.muted;
  ctx.fillText(fmtNum(targetP90, 0), endPt.x + 6, Math.max(pad.top + 8, yMap(targetP90)));
  ctx.fillText(fmtNum(targetP10, 0), endPt.x + 6, Math.min(pad.top + plotH - 8, yMap(targetP10)));

  // X Axis Year Labels
  ctx.fillStyle = T.muted;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  const stepLbl = Math.max(12, Math.floor(histDates.length / 6));
  for (let i = 0; i < histDates.length; i += stepLbl) {
    ctx.fillText(histDates[i].slice(0, 4), xHist(i), pad.top + plotH + 8);
  }
  const endYr = parseInt(DATA.metadata.end_date.slice(0, 4), 10) + Math.round(projMonths / 12);
  ctx.fillStyle = T.c2;
  ctx.fillText(projMonths < 12 ? '+' + projMonths + 'M' : String(endYr), endPt.x, pad.top + plotH + 8);

  // Hover crosshair
  if (hoverX !== null && hoverX >= pad.left && hoverX <= w - pad.right) {
    ctx.strokeStyle = withAlpha(T.fg, 0.35);
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(hoverX, pad.top);
    ctx.lineTo(hoverX, pad.top + plotH);
    ctx.stroke();

    if (hoverX <= xNow) {
      const idx = Math.round(((hoverX - pad.left) / histW) * (histDates.length - 1));
      const clamped = Math.max(0, Math.min(histDates.length - 1, idx));
      const px = xHist(clamped), py = yMap(histPrices[clamped]);
      ctx.fillStyle = T.c1;
      ctx.beginPath(); ctx.arc(px, py, 4, 0, Math.PI * 2); ctx.fill();

      const globalIdx = startIdx + clamped;
      const ensVal = hObj.series.ensemble[globalIdx];
      tooltip.innerHTML = `
        <div class="font-semibold mb-1">${histDates[clamped]}</div>
        <div class="flex justify-between gap-3"><span class="text-[var(--muted-foreground)]">S&amp;P 500:</span><span class="font-mono">${fmtNum(histPrices[clamped], 1)}</span></div>
        <div class="flex justify-between gap-3"><span class="text-[var(--muted-foreground)]">${state.horizon} OOS Pred:</span><span class="font-mono">${fmtSigned(ensVal, 1)}</span></div>
      `;
    } else {
      const frac = Math.min(1, Math.max(0, (hoverX - xNow) / projW));
      const sIdx = Math.round(frac * projSteps);
      const fp = fanPts[sIdx];
      ctx.fillStyle = T.c2;
      ctx.beginPath(); ctx.arc(fp.x, yMap(fp.med), 4, 0, Math.PI * 2); ctx.fill();
      tooltip.innerHTML = `
        <div class="font-semibold mb-1">Forecast (+${Math.round(frac * projMonths)}M)</div>
        <div class="flex justify-between gap-3"><span class="text-[var(--muted-foreground)]">Median:</span><span class="font-mono font-semibold">${fmtNum(fp.med, 0)}</span></div>
        <div class="flex justify-between gap-3"><span class="text-[var(--muted-foreground)]">80% Band:</span><span class="font-mono">${fmtNum(fp.p10, 0)} – ${fmtNum(fp.p90, 0)}</span></div>
      `;
    }
    tooltip.style.display = 'block';
    const tx = hoverX + 14 + 190 > w ? hoverX - 195 : hoverX + 14;
    tooltip.style.left = Math.max(6, tx) + 'px';
    tooltip.style.top = '18px';
  } else {
    tooltip.style.display = 'none';
  }
}

// --- CHART 1B: WALK-FORWARD OOS PREDICTED VS ACTUAL ---
function drawOOSChart(hoverX = null) {
  const canvas = document.getElementById('oos-canvas');
  const tooltip = document.getElementById('oos-tooltip');
  if (!canvas || canvas.offsetParent === null) return;

  const { ctx, w, h } = setupCanvas(canvas);
  const T = getThemeColors();
  const hObj = DATA.horizons[state.horizon];

  const totalHist = DATA.dates.length;
  const startIdx = Math.max(0, totalHist - state.zoomMonths);
  const dates = DATA.dates.slice(startIdx);
  const actual = hObj.series.actual.slice(startIdx);
  const pred = hObj.series.ensemble.slice(startIdx);

  const vals = actual.concat(pred).filter(v => v !== null);
  const minY = Math.min(-5, ...vals) - 2;
  const maxY = Math.max(10, ...vals) + 2;

  const pad = { top: 18, right: 20, bottom: 28, left: 50 };
  const plotW = w - pad.left - pad.right;
  const plotH = h - pad.top - pad.bottom;

  const xMap = (i) => pad.left + (i / Math.max(1, dates.length - 1)) * plotW;
  const yMap = (v) => pad.top + plotH * (1 - (v - minY) / (maxY - minY));

  // Grid & Y labels
  ctx.strokeStyle = withAlpha(T.border, 0.5);
  ctx.fillStyle = T.muted;
  ctx.font = '12px system-ui, sans-serif';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  for (let i = 0; i <= 4; i++) {
    const val = minY + (i / 4) * (maxY - minY);
    const y = yMap(val);
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
    ctx.fillText(val.toFixed(0) + '%', pad.left - 7, y);
  }

  // Zero line
  if (minY < 0 && maxY > 0) {
    ctx.strokeStyle = withAlpha(T.fg, 0.35);
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(pad.left, yMap(0)); ctx.lineTo(w - pad.right, yMap(0)); ctx.stroke();
  }

  // Recession shading
  ctx.fillStyle = T.isLight ? 'rgba(100,116,139,0.12)' : 'rgba(148,163,184,0.11)';
  DATA.usrec_spans.forEach(([s, e]) => {
    const rs = Math.max(s, startIdx) - startIdx;
    const re = Math.min(e, totalHist - 1) - startIdx;
    if (re >= 0 && rs < dates.length && re >= rs) {
      ctx.fillRect(xMap(rs), pad.top, Math.max(2, xMap(re) - xMap(rs)), plotH);
    }
  });

  // Actual Return Line
  const drawSeries = (arr, color, width, dash = []) => {
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.setLineDash(dash);
    ctx.beginPath();
    let started = false;
    arr.forEach((v, i) => {
      if (v === null) { started = false; return; }
      const x = xMap(i), y = yMap(v);
      if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
    });
    ctx.stroke();
    ctx.restore();
  };

  drawSeries(actual, withAlpha(T.c1, 0.72), 1.7);
  drawSeries(pred, T.c2, 2.2);

  // X Labels
  ctx.fillStyle = T.muted;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  const step = Math.max(12, Math.floor(dates.length / 6));
  for (let i = 0; i < dates.length; i += step) {
    ctx.fillText(dates[i].slice(0, 4), xMap(i), pad.top + plotH + 7);
  }

  // Hover
  if (hoverX !== null && hoverX >= pad.left && hoverX <= w - pad.right) {
    const idx = Math.max(0, Math.min(dates.length - 1, Math.round(((hoverX - pad.left) / plotW) * (dates.length - 1))));
    const px = xMap(idx);
    ctx.strokeStyle = withAlpha(T.fg, 0.35);
    ctx.beginPath(); ctx.moveTo(px, pad.top); ctx.lineTo(px, pad.top + plotH); ctx.stroke();

    if (actual[idx] !== null) {
      ctx.fillStyle = T.c1; ctx.beginPath(); ctx.arc(px, yMap(actual[idx]), 3.5, 0, Math.PI * 2); ctx.fill();
    }
    if (pred[idx] !== null) {
      ctx.fillStyle = T.c2; ctx.beginPath(); ctx.arc(px, yMap(pred[idx]), 4, 0, Math.PI * 2); ctx.fill();
    }
    tooltip.innerHTML = `
      <div class="font-semibold mb-1">${dates[idx]} (${hObj.label})</div>
      <div class="flex justify-between gap-3"><span style="color:var(--chart-2)">OOS Forecast:</span><span class="font-mono font-semibold">${fmtSigned(pred[idx], 1)}</span></div>
      <div class="flex justify-between gap-3"><span style="color:var(--chart-1)">Realized:</span><span class="font-mono">${fmtSigned(actual[idx], 1)}</span></div>
    `;
    tooltip.style.display = 'block';
    const tx = px + 14 + 195 > w ? px - 200 : px + 14;
    tooltip.style.left = Math.max(6, tx) + 'px';
    tooltip.style.top = '16px';
  } else {
    tooltip.style.display = 'none';
  }
}

// --- ATTRIBUTION & MODEL BREAKDOWN ---
function renderForecastDetails() {
  const hObj = DATA.horizons[state.horizon];
  const m = hObj.metrics.ensemble;
  const latest = hObj.latest;
  const basePrice = DATA.metadata.latest_daily_sp500_close || DATA.metadata.latest_monthly_sp500;

  document.getElementById('fan-chart-title').textContent =
    `S&P 500 Historical Trajectory & ${hObj.label} Forecast Cone`;
  document.getElementById('oos-chart-title').textContent =
    `Walk-Forward Out-of-Sample Predicted vs. Realized ${hObj.label} Returns`;
  document.getElementById('oos-chart-badges').innerHTML = `
    <span class="inline-flex items-center gap-1 text-[var(--muted-foreground)]"><span class="w-2.5 h-0.5 inline-block" style="background:var(--chart-1)"></span>Actual</span>
    <span class="inline-flex items-center gap-1 text-[var(--muted-foreground)]"><span class="w-2.5 h-0.5 inline-block" style="background:var(--chart-2)"></span>Ensemble OOS</span>
    <span class="px-2 py-0.5 rounded bg-[var(--background)] border border-[var(--border)]">IC: <strong>${m.ic !== null ? m.ic.toFixed(2) : '—'}</strong></span>
    <span class="px-2 py-0.5 rounded bg-[var(--background)] border border-[var(--border)]">Hit: <strong>${m.hit_rate !== null ? m.hit_rate.toFixed(1) + '%' : '—'}</strong></span>
  `;

  // Feature Attribution diverging bars
  const attrs = hObj.attributions;
  const maxAbs = Math.max(1.0, ...attrs.map(a => Math.abs(a.contribution || 0)));
  document.getElementById('attr-title').textContent =
    `Indicator Attribution — ${hObj.label} Drivers (Dec 2026)`;
  document.getElementById('attribution-bars').innerHTML = attrs.map(a => {
    const c = a.contribution || 0;
    const pctW = Math.min(100, (Math.abs(c) / maxAbs) * 100);
    const isPos = c >= 0;
    return `
      <div class="grid grid-cols-12 items-center gap-2 text-xs">
        <div class="col-span-5 truncate" title="${a.label}: ${a.value}${a.unit} (z=${a.zscore})">
          <span class="font-medium">${a.label}</span>
          <span class="text-[var(--muted-foreground)] ml-1 tabular-nums">${a.value}${a.unit}</span>
        </div>
        <div class="col-span-5 flex items-center">
          <div class="w-1/2 flex justify-end pr-0.5">
            ${!isPos ? `<div class="h-3 rounded-l" style="width:${pctW}%;background:var(--error)"></div>` : ''}
          </div>
          <div class="w-px h-4 bg-[var(--border)] shrink-0"></div>
          <div class="w-1/2 flex justify-start pl-0.5">
            ${isPos ? `<div class="h-3 rounded-r" style="width:${pctW}%;background:var(--success)"></div>` : ''}
          </div>
        </div>
        <div class="col-span-2 text-right font-mono tabular-nums font-medium" style="color:${isPos ? 'var(--success)' : 'var(--error)'}">
          ${fmtSigned(c, 2, 'pp')}
        </div>
      </div>
    `;
  }).join('');

  // Model Breakdown & Price Targets
  const rows = [
    { name: 'Ensemble Forecast (Primary)', val: latest.ensemble, bold: true, color: 'var(--chart-2)' },
    { name: 'Ridge Regression (Linear)', val: latest.ridge },
    { name: 'Random Forest (Nonlinear)', val: latest.rf },
    { name: 'RSZ Forecast Combination', val: latest.combo },
    { name: '50-Year Historical Average', val: latest.hist_mean, muted: true }
  ];
  const suf = hObj.annualized ? '%/yr' : '%';
  document.getElementById('breakdown-title').textContent = `Multi-Model Consensus (${hObj.label})`;
  document.getElementById('model-breakdown').innerHTML = `
    <div class="space-y-2">
      ${rows.map(r => `
        <div class="flex items-center justify-between text-xs py-1.5 border-b border-[var(--border)]">
          <span class="${r.bold ? 'font-semibold' : r.muted ? 'text-[var(--muted-foreground)]' : ''}">${r.name}</span>
          <div class="flex items-center gap-3 tabular-nums">
            <span class="font-mono ${r.bold ? 'font-semibold text-sm' : ''}" style="${r.color ? 'color:' + r.color : ''}">${fmtSigned(r.val, 2, suf)}</span>
            <span class="text-[var(--muted-foreground)] font-mono w-16 text-right">${fmtNum(impliedPrice(basePrice, r.val, hObj.months, hObj.annualized), 0)}</span>
          </div>
        </div>
      `).join('')}
    </div>
    <div class="bg-[var(--background)] border border-[var(--border)] rounded-lg p-3 space-y-1.5 text-xs tabular-nums">
      <div class="font-medium">Calibrated Prediction Intervals (from 50Y OOS residuals)</div>
      <div class="flex justify-between">
        <span class="text-[var(--muted-foreground)]">50% Range (P25 – P75):</span>
        <span class="font-mono">${fmtSigned(latest.p25, 1, suf)} to ${fmtSigned(latest.p75, 1, suf)}</span>
      </div>
      <div class="flex justify-between">
        <span class="text-[var(--muted-foreground)]">80% Range (P10 – P90):</span>
        <span class="font-mono">${fmtSigned(latest.p10, 1, suf)} to ${fmtSigned(latest.p90, 1, suf)}</span>
      </div>
      <div class="flex justify-between">
        <span class="text-[var(--muted-foreground)]">80% Implied S&amp;P 500 Range:</span>
        <span class="font-mono font-semibold">${fmtNum(impliedPrice(basePrice, latest.p10, hObj.months, hObj.annualized), 0)} – ${fmtNum(impliedPrice(basePrice, latest.p90, hObj.months, hObj.annualized), 0)}</span>
      </div>
    </div>
  `;
}

// --- TAB 2: 50Y INDICATOR EXPLORER ---
function drawIndicatorChart(hoverX = null) {
  const canvas = document.getElementById('ind-canvas');
  const tooltip = document.getElementById('ind-tooltip');
  if (!canvas || canvas.offsetParent === null) return;

  const { ctx, w, h } = setupCanvas(canvas);
  const T = getThemeColors();
  const ind = DATA.indicators.find(x => x.id === state.selectedIndicator) || DATA.indicators[0];

  document.getElementById('ind-chart-title').textContent = `${ind.label} (${ind.unit}) — 50-Year History`;
  document.getElementById('ind-chart-desc').textContent = `${ind.description} Source: ${ind.source}.`;

  const dates = DATA.dates;
  const series = ind.series;
  const overlayArr = state.indOverlay === 'none' ? null : DATA.horizons[state.indOverlay].series.actual;

  const pad = { top: 18, right: overlayArr ? 52 : 20, bottom: 28, left: 54 };
  const plotW = w - pad.left - pad.right;
  const plotH = h - pad.top - pad.bottom;

  const valid = series.filter(v => v !== null);
  const minY = Math.min(...valid);
  const maxY = Math.max(...valid);
  const spanY = (maxY - minY) || 1;
  const yLo = minY - spanY * 0.08;
  const yHi = maxY + spanY * 0.08;

  const xMap = (i) => pad.left + (i / Math.max(1, dates.length - 1)) * plotW;
  const yMap = (v) => pad.top + plotH * (1 - (v - yLo) / (yHi - yLo));

  // Grid & Left Y axis
  ctx.strokeStyle = withAlpha(T.border, 0.5);
  ctx.fillStyle = T.muted;
  ctx.font = '12px system-ui, sans-serif';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  for (let i = 0; i <= 4; i++) {
    const val = yLo + (i / 4) * (yHi - yLo);
    const y = yMap(val);
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
    ctx.fillText(val.toFixed(Math.abs(val) >= 100 ? 0 : 1), pad.left - 7, y);
  }

  // NBER Recession Shading
  ctx.fillStyle = T.isLight ? 'rgba(100,116,139,0.12)' : 'rgba(148,163,184,0.11)';
  DATA.usrec_spans.forEach(([s, e]) => {
    ctx.fillRect(xMap(s), pad.top, Math.max(2, xMap(e) - xMap(s)), plotH);
  });

  // 50Y Mean Line
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = withAlpha(T.warning, 0.7);
  ctx.beginPath();
  ctx.moveTo(pad.left, yMap(ind.mean_50y));
  ctx.lineTo(w - pad.right, yMap(ind.mean_50y));
  ctx.stroke();
  ctx.restore();

  // Optional Right-Axis Forward Return Overlay
  let yMap2 = null;
  if (overlayArr) {
    const v2 = overlayArr.filter(v => v !== null);
    const min2 = Math.min(-5, ...v2) - 2;
    const max2 = Math.max(10, ...v2) + 2;
    yMap2 = (v) => pad.top + plotH * (1 - (v - min2) / (max2 - min2));

    ctx.strokeStyle = withAlpha(T.c2, 0.65);
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    let started = false;
    overlayArr.forEach((v, i) => {
      if (v === null) { started = false; return; }
      const x = xMap(i), y = yMap2(v);
      if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
    });
    ctx.stroke();

    ctx.fillStyle = T.c2;
    ctx.textAlign = 'left';
    for (let i = 0; i <= 4; i++) {
      const val = min2 + (i / 4) * (max2 - min2);
      ctx.fillText(val.toFixed(0) + '%', w - pad.right + 6, yMap2(val));
    }
  }

  // Indicator Main Line
  ctx.strokeStyle = T.c1;
  ctx.lineWidth = 2.1;
  ctx.beginPath();
  series.forEach((v, i) => {
    if (v === null) return;
    const x = xMap(i), y = yMap(v);
    if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
  });
  ctx.stroke();

  // X Labels
  ctx.fillStyle = T.muted;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  for (let i = 0; i < dates.length; i += Math.floor(dates.length / 6)) {
    ctx.fillText(dates[i].slice(0, 4), xMap(i), pad.top + plotH + 7);
  }

  if (hoverX !== null && hoverX >= pad.left && hoverX <= w - pad.right) {
    const idx = Math.max(0, Math.min(dates.length - 1, Math.round(((hoverX - pad.left) / plotW) * (dates.length - 1))));
    const px = xMap(idx);
    ctx.strokeStyle = withAlpha(T.fg, 0.35);
    ctx.beginPath(); ctx.moveTo(px, pad.top); ctx.lineTo(px, pad.top + plotH); ctx.stroke();
    ctx.fillStyle = T.c1; ctx.beginPath(); ctx.arc(px, yMap(series[idx]), 4, 0, Math.PI * 2); ctx.fill();

    let extra = '';
    if (overlayArr && overlayArr[idx] !== null) {
      ctx.fillStyle = T.c2; ctx.beginPath(); ctx.arc(px, yMap2(overlayArr[idx]), 3.5, 0, Math.PI * 2); ctx.fill();
      extra = `<div class="flex justify-between gap-3"><span style="color:var(--chart-2)">Fwd ${state.indOverlay}:</span><span class="font-mono">${fmtSigned(overlayArr[idx], 1)}</span></div>`;
    }
    tooltip.innerHTML = `
      <div class="font-semibold mb-1">${dates[idx]}</div>
      <div class="flex justify-between gap-3"><span class="text-[var(--muted-foreground)]">${ind.label}:</span><span class="font-mono font-semibold">${series[idx]}${ind.unit}</span></div>
      <div class="flex justify-between gap-3"><span class="text-[var(--muted-foreground)]">50Y Avg:</span><span class="font-mono">${ind.mean_50y}${ind.unit}</span></div>
      ${extra}
    `;
    tooltip.style.display = 'block';
    const tx = px + 14 + 210 > w ? px - 215 : px + 14;
    tooltip.style.left = Math.max(6, tx) + 'px';
    tooltip.style.top = '16px';
  } else {
    tooltip.style.display = 'none';
  }
}

function renderIndicatorScorecard() {
  const mt = DATA.modern_telemetry;
  document.getElementById('modern-telemetry').innerHTML = [
    ['10Y–2Y Spread', fmtSigned(mt.t10y2y, 2)],
    ['High-Yield OAS', fmtNum(mt.hy_oas, 2) + '%'],
    ['Cboe VIX', fmtNum(mt.vix, 2)],
    ['VIX / VIX3M', fmtNum(mt.vix_term_ratio, 3)]
  ].map(([k, v]) => `
    <span class="px-2.5 py-1 rounded-md bg-[var(--background)] border border-[var(--border)]">
      <span class="text-[var(--muted-foreground)]">${k}:</span> <strong class="ml-1">${v}</strong>
    </span>
  `).join('');

  const cats = ['All', ...Array.from(new Set(DATA.indicators.map(i => i.category)))];
  document.getElementById('cat-filters').innerHTML = cats.map(c => {
    const active = state.catFilter === c;
    return `<button data-cat="${c}" class="cat-btn px-2.5 py-1 rounded-md text-xs cursor-pointer border ${active ? 'bg-[var(--primary)] text-[var(--primary-foreground)] border-[var(--primary)]' : 'bg-[var(--background)] text-[var(--muted-foreground)] border-[var(--border)]'}">${c}</button>`;
  }).join('');

  document.querySelectorAll('.cat-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      state.catFilter = btn.dataset.cat;
      renderIndicatorScorecard();
    });
  });

  const filtered = state.catFilter === 'All'
    ? DATA.indicators
    : DATA.indicators.filter(i => i.category === state.catFilter);

  document.getElementById('scorecard-tbody').innerHTML = filtered.map(ind => {
    const selected = ind.id === state.selectedIndicator;
    const sigColor = ind.signal === 'Bullish' ? 'var(--success)' : ind.signal === 'Bearish' ? 'var(--error)' : 'var(--warning)';
    return `
      <tr data-ind="${ind.id}" class="ind-row cursor-pointer transition hover:bg-[var(--background)] ${selected ? 'bg-[var(--background)]' : ''}">
        <td class="py-2.5 pr-3 font-medium">
          ${selected ? '<span class="inline-block w-1.5 h-1.5 rounded-full mr-1.5" style="background:var(--primary)"></span>' : ''}${ind.label}
        </td>
        <td class="py-2.5 px-2 text-[var(--muted-foreground)]">${ind.category}</td>
        <td class="py-2.5 px-2 text-right font-mono tabular-nums font-semibold">${ind.current}${ind.unit}</td>
        <td class="py-2.5 px-2 text-right font-mono tabular-nums text-[var(--muted-foreground)]">${fmtSigned(ind.change_12m, 2, '')}</td>
        <td class="py-2.5 px-2">
          <div class="flex items-center gap-2">
            <div class="w-16 h-1.5 rounded-full bg-[var(--border)] overflow-hidden">
              <div class="h-full rounded-full" style="width:${ind.percentile_50y}%;background:var(--chart-1)"></div>
            </div>
            <span class="font-mono tabular-nums text-[var(--muted-foreground)]">${ind.percentile_50y.toFixed(0)}th</span>
          </div>
        </td>
        <td class="py-2.5 px-2 text-right font-mono tabular-nums">${fmtSigned(ind.zscore_50y, 2, 'σ')}</td>
        <td class="py-2.5 px-2 text-right font-mono tabular-nums">${fmtSigned(ind.corr_12m, 2, '')}</td>
        <td class="py-2.5 px-2 text-right font-mono tabular-nums font-medium">${fmtSigned(ind.corr_10y, 2, '')}</td>
        <td class="py-2.5 pl-2 text-right">
          <span class="inline-block px-2 py-0.5 rounded-full text-xs font-medium border" style="color:${sigColor};border-color:${sigColor}">${ind.signal}</span>
        </td>
      </tr>
    `;
  }).join('');

  document.querySelectorAll('.ind-row').forEach(tr => {
    tr.addEventListener('click', () => {
      state.selectedIndicator = tr.dataset.ind;
      renderIndicatorScorecard();
      drawIndicatorChart();
    });
  });
}

// --- TAB 3: CORRELATIONS & VALIDATION ---
function renderValidationTab() {
  const sorted = [...DATA.correlations].sort((a, b) => Math.abs(b.corrs['10Y'] || 0) - Math.abs(a.corrs['10Y'] || 0));
  const cellBg = (r) => {
    if (r === null || r === undefined) return '';
    const a = Math.min(0.45, Math.abs(r) * 0.62);
    return r >= 0 ? `rgba(34,197,94,${a.toFixed(2)})` : `rgba(239,68,68,${a.toFixed(2)})`;
  };

  document.getElementById('heatmap-tbody').innerHTML = sorted.map(row => `
    <tr>
      <td class="py-2 pr-3 font-medium">${row.label}</td>
      <td class="py-2 px-2 text-[var(--muted-foreground)]">${row.category}</td>
      ${['3M', '12M', '3Y', '10Y'].map(hk => {
        const val = row.corrs[hk];
        return `<td class="py-2 px-2 text-center font-mono tabular-nums font-medium" style="background:${cellBg(val)}">${fmtSigned(val, 2, '')}</td>`;
      }).join('')}
    </tr>
  `).join('');

  // Validation table
  const modelLabels = { ensemble: 'Ensemble', ridge: 'Ridge', rf: 'Random Forest', combo: 'RSZ Combo' };
  const vRows = [];
  ['3M', '12M', '3Y', '10Y'].forEach(hk => {
    const hObj = DATA.horizons[hk];
    ['ensemble', 'ridge', 'rf', 'combo'].forEach((mk, idx) => {
      const mt = hObj.metrics[mk];
      const isEns = mk === 'ensemble';
      vRows.push(`
        <tr class="${isEns ? 'bg-[var(--background)] font-medium' : ''}">
          <td class="py-1.5 pr-3 ${idx === 0 ? 'font-semibold' : 'text-[var(--muted-foreground)]'}">${idx === 0 ? hObj.label : ''}</td>
          <td class="py-1.5 px-2">${modelLabels[mk]}</td>
          <td class="py-1.5 px-2 text-right font-mono tabular-nums">${mt.n}</td>
          <td class="py-1.5 px-2 text-right font-mono tabular-nums" style="color:${(mt.ic || 0) >= 0.1 ? 'var(--success)' : ''}">${fmtSigned(mt.ic, 3, '')}</td>
          <td class="py-1.5 px-2 text-right font-mono tabular-nums">${mt.hit_rate !== null ? mt.hit_rate.toFixed(1) + '%' : '—'}</td>
          <td class="py-1.5 px-2 text-right font-mono tabular-nums">${mt.rmse !== null ? mt.rmse.toFixed(2) + '%' : '—'}</td>
          <td class="py-1.5 pl-2 text-right font-mono tabular-nums text-[var(--muted-foreground)]">${mt.r2 !== null ? mt.r2.toFixed(3) : '—'}</td>
        </tr>
      `);
    });
  });
  document.getElementById('validation-tbody').innerHTML = vRows.join('');

  // Backtest KPIs
  const bm = DATA.backtest.metrics;
  document.getElementById('bt-kpis').innerHTML = [
    ['Strategy CAGR', bm.strategy.cagr + '%', `vs. B&H ${bm.buy_hold.cagr}%`],
    ['Strategy Volatility', bm.strategy.vol + '%', `vs. B&H ${bm.buy_hold.vol}%`],
    ['Sharpe Ratio', bm.strategy.sharpe.toFixed(2), `vs. B&H ${bm.buy_hold.sharpe.toFixed(2)}`],
    ['Max Drawdown', bm.strategy.max_drawdown + '%', `vs. B&H ${bm.buy_hold.max_drawdown}% (Avg Eq ${DATA.backtest.avg_equity_weight}%)`]
  ].map(([k, v, sub]) => `
    <div class="bg-[var(--background)] border border-[var(--border)] rounded-lg p-2.5">
      <div class="text-xs text-[var(--muted-foreground)]">${k}</div>
      <div class="text-base font-semibold tabular-nums mt-0.5">${v}</div>
      <div class="text-xs text-[var(--muted-foreground)] tabular-nums">${sub}</div>
    </div>
  `).join('');
}

function drawBacktestChart(hoverX = null) {
  const canvas = document.getElementById('bt-canvas');
  const tooltip = document.getElementById('bt-tooltip');
  if (!canvas || canvas.offsetParent === null) return;

  const { ctx, w, h } = setupCanvas(canvas);
  const T = getThemeColors();
  const bt = DATA.backtest;

  const pad = { top: 18, right: 20, bottom: 28, left: 56 };
  const plotW = w - pad.left - pad.right;
  const plotH = h - pad.top - pad.bottom;

  const allV = bt.buy_hold.concat(bt.strategy);
  const minY = Math.max(50, Math.min(...allV) * 0.9);
  const maxY = Math.max(...allV) * 1.1;

  const xMap = (i) => pad.left + (i / Math.max(1, bt.dates.length - 1)) * plotW;
  const yMap = (v) => pad.top + plotH * (1 - (Math.log(v) - Math.log(minY)) / (Math.log(maxY) - Math.log(minY)));

  ctx.strokeStyle = withAlpha(T.border, 0.5);
  ctx.fillStyle = T.muted;
  ctx.font = '12px system-ui, sans-serif';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  for (let i = 0; i <= 4; i++) {
    const val = Math.exp(Math.log(minY) + (i / 4) * (Math.log(maxY) - Math.log(minY)));
    const y = yMap(val);
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
    ctx.fillText('$' + (val >= 1000 ? (val / 1000).toFixed(1) + 'k' : val.toFixed(0)), pad.left - 7, y);
  }

  const drawLine = (arr, color, lw) => {
    ctx.strokeStyle = color;
    ctx.lineWidth = lw;
    ctx.beginPath();
    arr.forEach((v, i) => i === 0 ? ctx.moveTo(xMap(i), yMap(v)) : ctx.lineTo(xMap(i), yMap(v)));
    ctx.stroke();
  };
  drawLine(bt.buy_hold, T.c1, 1.8);
  drawLine(bt.strategy, T.c2, 2.2);

  ctx.fillStyle = T.muted;
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  for (let i = 0; i < bt.dates.length; i += Math.floor(bt.dates.length / 6)) {
    ctx.fillText(bt.dates[i].slice(0, 4), xMap(i), pad.top + plotH + 7);
  }

  if (hoverX !== null && hoverX >= pad.left && hoverX <= w - pad.right) {
    const idx = Math.max(0, Math.min(bt.dates.length - 1, Math.round(((hoverX - pad.left) / plotW) * (bt.dates.length - 1))));
    const px = xMap(idx);
    ctx.strokeStyle = withAlpha(T.fg, 0.35);
    ctx.beginPath(); ctx.moveTo(px, pad.top); ctx.lineTo(px, pad.top + plotH); ctx.stroke();
    ctx.fillStyle = T.c2; ctx.beginPath(); ctx.arc(px, yMap(bt.strategy[idx]), 4, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = T.c1; ctx.beginPath(); ctx.arc(px, yMap(bt.buy_hold[idx]), 3.5, 0, Math.PI * 2); ctx.fill();

    tooltip.innerHTML = `
      <div class="font-semibold mb-1">${bt.dates[idx]}</div>
      <div class="flex justify-between gap-3"><span style="color:var(--chart-2)">Strategy:</span><span class="font-mono font-semibold">$${fmtNum(bt.strategy[idx], 0)}</span></div>
      <div class="flex justify-between gap-3"><span style="color:var(--chart-1)">Buy &amp; Hold:</span><span class="font-mono">$${fmtNum(bt.buy_hold[idx], 0)}</span></div>
    `;
    tooltip.style.display = 'block';
    const tx = px + 14 + 190 > w ? px - 195 : px + 14;
    tooltip.style.left = Math.max(6, tx) + 'px';
    tooltip.style.top = '16px';
  } else {
    tooltip.style.display = 'none';
  }
}

// --- TAB 4: MACRO STRESS TEST SIMULATOR ---
const SIM_SLIDER_IDS = [
  'YIELD_CURVE_10Y3M', 'FEDFUNDS_12M_CHG', 'CREDIT_SPREAD_BAA_AAA', 'NFCI',
  'REAL_M2_YOY', 'PERMIT_YOY', 'ICSA_YOY', 'SHILLER_CAPE', 'EXCESS_CAPE_YIELD', 'HH_EQUITY_ALLOC'
];

function predictSimHorizon(hKey, valMap) {
  const hObj = DATA.horizons[hKey];
  const sm = hObj.simulator_model;
  let pred = sm.intercept;
  sm.features.forEach((fid, idx) => {
    const raw = valMap[fid];
    const z = Math.max(-3.5, Math.min(3.5, (raw - sm.means[idx]) / (sm.stds[idx] || 1)));
    pred += sm.coefs[idx] * z;
  });
  return Math.max(sm.clip[0], Math.min(sm.clip[1], pred));
}

function buildSimulatorControls() {
  document.getElementById('preset-buttons').innerHTML = DATA.presets.map((p, idx) => `
    <button data-pidx="${idx}" class="preset-btn px-2.5 py-1 rounded-md text-xs border border-[var(--border)] bg-[var(--background)] hover:border-[var(--primary)] cursor-pointer transition">${p.name}</button>
  `).join('');

  document.querySelectorAll('.preset-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const preset = DATA.presets[parseInt(btn.dataset.pidx, 10)];
      Object.assign(state.simValues, preset.values);
      renderSimulatorSliders();
      updateSimulatorOutput();
    });
  });

  renderSimulatorSliders();
  updateSimulatorOutput();
}

function renderSimulatorSliders() {
  const indMap = Object.fromEntries(DATA.indicators.map(i => [i.id, i]));
  document.getElementById('sim-sliders').innerHTML = SIM_SLIDER_IDS.map(fid => {
    const ind = indMap[fid];
    const val = state.simValues[fid];
    const diff = val - ind.current;
    return `
      <div class="bg-[var(--background)] border border-[var(--border)] rounded-lg px-3 py-2 space-y-1">
        <div class="flex items-center justify-between text-xs">
          <span class="font-medium">${ind.label}</span>
          <span class="font-mono tabular-nums">
            <strong id="sim-val-${fid}">${val.toFixed(2)}${ind.unit}</strong>
            <span id="sim-diff-${fid}" class="text-[var(--muted-foreground)] ml-1">${Math.abs(diff) > 0.01 ? '(' + fmtSigned(diff, 2, '') + ')' : '(today)'}</span>
          </span>
        </div>
        <input type="range" data-fid="${fid}" class="sim-range w-full" min="${ind.sim_min}" max="${ind.sim_max}" step="${ind.sim_step}" value="${val}" />
      </div>
    `;
  }).join('');

  document.querySelectorAll('.sim-range').forEach(inp => {
    inp.addEventListener('input', () => {
      const fid = inp.dataset.fid;
      const ind = indMap[fid];
      const val = parseFloat(inp.value);
      state.simValues[fid] = val;
      const diff = val - ind.current;
      document.getElementById(`sim-val-${fid}`).textContent = val.toFixed(2) + ind.unit;
      document.getElementById(`sim-diff-${fid}`).textContent = Math.abs(diff) > 0.01 ? `(${fmtSigned(diff, 2, '')})` : '(today)';
      updateSimulatorOutput();
    });
  });
}

function updateSimulatorOutput() {
  const basePrice = DATA.metadata.latest_daily_sp500_close || DATA.metadata.latest_monthly_sp500;
  const todayVals = Object.fromEntries(DATA.indicators.map(i => [i.id, i.current]));
  const hKeys = ['3M', '12M', '3Y', '10Y'];

  const simResults = hKeys.map(hk => {
    const hObj = DATA.horizons[hk];
    const simRet = predictSimHorizon(hk, state.simValues);
    const baseRet = predictSimHorizon(hk, todayVals);
    const delta = simRet - baseRet;
    const rq = hObj.residual_quantiles;
    return {
      key: hk,
      label: hObj.label,
      months: hObj.months,
      annualized: hObj.annualized,
      simRet,
      baseRet,
      delta,
      p10: simRet + rq.q10,
      p90: simRet + rq.q90,
      target: impliedPrice(basePrice, simRet, hObj.months, hObj.annualized)
    };
  });

  document.getElementById('sim-cards').innerHTML = simResults.map(r => {
    const suf = r.annualized ? '%/yr' : '%';
    const dColor = r.delta >= 0.05 ? 'var(--success)' : r.delta <= -0.05 ? 'var(--error)' : 'var(--muted-foreground)';
    return `
      <div class="bg-[var(--background)] border border-[var(--border)] rounded-xl p-3 space-y-1">
        <div class="text-xs text-[var(--muted-foreground)]">${r.label}</div>
        <div class="text-lg font-semibold tabular-nums" style="color:${r.simRet >= 0 ? 'var(--success)' : 'var(--error)'}">${fmtSigned(r.simRet, 2, suf)}</div>
        <div class="flex items-center justify-between text-xs tabular-nums">
          <span style="color:${dColor}">Δ ${fmtSigned(r.delta, 2, 'pp')}</span>
          <span class="text-[var(--muted-foreground)] font-mono">SPX ${fmtNum(r.target, 0)}</span>
        </div>
      </div>
    `;
  }).join('');

  drawSimChart(simResults);
}

function drawSimChart(simResults) {
  const canvas = document.getElementById('sim-canvas');
  if (!canvas || canvas.offsetParent === null) return;
  const { ctx, w, h } = setupCanvas(canvas);
  const T = getThemeColors();

  const pad = { top: 20, right: 20, bottom: 32, left: 46 };
  const plotW = w - pad.left - pad.right;
  const plotH = h - pad.top - pad.bottom;

  const allV = simResults.flatMap(r => [r.p10, r.p90, r.baseRet, 0]);
  const minY = Math.min(-15, ...allV) - 3;
  const maxY = Math.max(20, ...allV) + 3;
  const yMap = (v) => pad.top + plotH * (1 - (v - minY) / (maxY - minY));

  ctx.strokeStyle = withAlpha(T.border, 0.5);
  ctx.fillStyle = T.muted;
  ctx.font = '12px system-ui, sans-serif';
  ctx.textAlign = 'right';
  ctx.textBaseline = 'middle';
  for (let i = 0; i <= 4; i++) {
    const val = minY + (i / 4) * (maxY - minY);
    const y = yMap(val);
    ctx.beginPath(); ctx.moveTo(pad.left, y); ctx.lineTo(w - pad.right, y); ctx.stroke();
    ctx.fillText(val.toFixed(0) + '%', pad.left - 6, y);
  }

  ctx.strokeStyle = withAlpha(T.fg, 0.35);
  ctx.beginPath(); ctx.moveTo(pad.left, yMap(0)); ctx.lineTo(w - pad.right, yMap(0)); ctx.stroke();

  const colW = plotW / simResults.length;
  simResults.forEach((r, idx) => {
    const cx = pad.left + colW * (idx + 0.5);
    const y10 = yMap(r.p10), y90 = yMap(r.p90), ySim = yMap(r.simRet), yBase = yMap(r.baseRet);

    // 80% CI whisker bar
    ctx.fillStyle = withAlpha(T.c2, 0.22);
    ctx.fillRect(cx - 18, y90, 36, Math.max(2, y10 - y90));
    ctx.strokeStyle = T.c2;
    ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(cx, y90); ctx.lineTo(cx, y10); ctx.stroke();

    // Baseline marker (Today)
    ctx.fillStyle = T.muted;
    ctx.beginPath(); ctx.arc(cx - 10, yBase, 4, 0, Math.PI * 2); ctx.fill();

    // Simulated forecast dot
    ctx.fillStyle = r.simRet >= 0 ? T.success : T.error;
    ctx.beginPath(); ctx.arc(cx, ySim, 6, 0, Math.PI * 2); ctx.fill();

    // Labels
    ctx.fillStyle = T.fg;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'bottom';
    ctx.fillText(fmtSigned(r.simRet, 1), cx, Math.min(y90, ySim) - 4);
    ctx.fillStyle = T.muted;
    ctx.textBaseline = 'top';
    ctx.fillText(r.key, cx, pad.top + plotH + 8);
  });
}

// --- EVENT WIRING & RENDER ORCHESTRATION ---
function attachHover(canvasId, drawFn) {
  const c = document.getElementById(canvasId);
  if (!c) return;
  const onMove = (clientX) => {
    const rect = c.getBoundingClientRect();
    drawFn(clientX - rect.left);
  };
  c.addEventListener('mousemove', e => onMove(e.clientX));
  c.addEventListener('touchmove', e => { if (e.touches[0]) onMove(e.touches[0].clientX); }, { passive: true });
  c.addEventListener('mouseleave', () => drawFn(null));
}

function updateActiveButtons() {
  document.querySelectorAll('.tab-btn').forEach(btn => {
    const active = btn.dataset.tab === state.activeTab;
    btn.className = `tab-btn px-3 py-1.5 rounded-lg text-xs font-medium transition cursor-pointer ${
      active
        ? 'bg-[var(--primary)] text-[var(--primary-foreground)]'
        : 'text-[var(--muted-foreground)] hover:text-[var(--foreground)] hover:bg-[var(--background)]'
    }`;
  });
  document.querySelectorAll('.tab-panel').forEach(p => {
    p.classList.toggle('hidden', p.id !== 'tab-' + state.activeTab);
  });

  document.querySelectorAll('.h-btn').forEach(btn => {
    const active = btn.dataset.h === state.horizon;
    btn.className = `h-btn px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer ${
      active ? 'bg-[var(--primary)] text-[var(--primary-foreground)]' : 'text-[var(--muted-foreground)] hover:text-[var(--foreground)]'
    }`;
  });
  document.querySelectorAll('.z-btn').forEach(btn => {
    const active = parseInt(btn.dataset.z, 10) === state.zoomMonths;
    btn.className = `z-btn px-2 py-1 rounded-md text-xs font-medium cursor-pointer ${
      active ? 'bg-[var(--primary)] text-[var(--primary-foreground)]' : 'text-[var(--muted-foreground)] hover:text-[var(--foreground)]'
    }`;
  });
}

function renderActiveTab() {
  updateActiveButtons();
  if (state.activeTab === 'forecast') {
    renderForecastDetails();
    requestAnimationFrame(() => { drawFanChart(); drawOOSChart(); });
  } else if (state.activeTab === 'indicators') {
    renderIndicatorScorecard();
    requestAnimationFrame(() => drawIndicatorChart());
  } else if (state.activeTab === 'validation') {
    renderValidationTab();
    requestAnimationFrame(() => drawBacktestChart());
  } else if (state.activeTab === 'simulator') {
    requestAnimationFrame(() => updateSimulatorOutput());
  }
}

document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => { state.activeTab = btn.dataset.tab; renderActiveTab(); });
});
document.querySelectorAll('.h-btn').forEach(btn => {
  btn.addEventListener('click', () => { state.horizon = btn.dataset.h; renderActiveTab(); });
});
document.querySelectorAll('.z-btn').forEach(btn => {
  btn.addEventListener('click', () => { state.zoomMonths = parseInt(btn.dataset.z, 10); renderActiveTab(); });
});
document.getElementById('log-scale-toggle').addEventListener('change', e => {
  state.logScale = e.target.checked;
  drawFanChart();
});
document.getElementById('ind-overlay-select').addEventListener('change', e => {
  state.indOverlay = e.target.value;
  drawIndicatorChart();
});

attachHover('fan-canvas', drawFanChart);
attachHover('oos-canvas', drawOOSChart);
attachHover('ind-canvas', drawIndicatorChart);
attachHover('bt-canvas', drawBacktestChart);

window.addEventListener('resize', () => renderActiveTab());
window.addEventListener('themechange', () => renderActiveTab());

const themeToggleBtn = document.getElementById('theme-toggle-btn');
if (themeToggleBtn) {
  if (window.matchMedia && window.matchMedia('(prefers-color-scheme: light)').matches && !localStorage.getItem('spx_theme')) {
    document.documentElement.classList.add('light');
  } else if (localStorage.getItem('spx_theme') === 'light') {
    document.documentElement.classList.add('light');
  }
  themeToggleBtn.addEventListener('click', () => {
    const isLight = document.documentElement.classList.toggle('light');
    try { localStorage.setItem('spx_theme', isLight ? 'light' : 'dark'); } catch (_) {}
    window.dispatchEvent(new Event('themechange'));
  });
}

// Initial Boot
renderHeaderAndKPIs();
buildSimulatorControls();
renderActiveTab();
</script>
</body>
</html>
"""


def build_compact_payload(raw_payload: dict) -> dict:
    """Create a lossless compact payload (full 601 monthly observations) for embedding in HTML."""
    return {
        "metadata": raw_payload["metadata"],
        "dates": [d[:7] for d in raw_payload["dates"]],
        "sp500": [round(v, 1) if v is not None else None for v in raw_payload["sp500"]],
        "usrec_spans": raw_payload["usrec_spans"],
        "regime": raw_payload["regime"],
        "modern_telemetry": raw_payload["modern_telemetry"],
        "correlations": raw_payload["correlations"],
        "presets": raw_payload["presets"],
        "backtest": {
            "start_date": raw_payload["backtest"]["start_date"][:7],
            "end_date": raw_payload["backtest"]["end_date"][:7],
            "dates": [d[:7] for d in raw_payload["backtest"]["dates"]],
            "buy_hold": [round(v, 1) for v in raw_payload["backtest"]["buy_hold"]],
            "strategy": [round(v, 1) for v in raw_payload["backtest"]["strategy"]],
            "avg_equity_weight": raw_payload["backtest"]["avg_equity_weight"],
            "metrics": raw_payload["backtest"]["metrics"],
        },
        "horizons": {
            hk: {
                "key": hv["key"],
                "label": hv["label"],
                "months": hv["months"],
                "annualized": hv["annualized"],
                "latest": hv["latest"],
                "residual_quantiles": hv["residual_quantiles"],
                "metrics": hv["metrics"],
                "attributions": hv["attributions"],
                "simulator_model": hv["simulator_model"],
                "series": {
                    "actual": [round(x, 1) if x is not None else None for x in hv["series"]["actual"]],
                    "ensemble": [round(x, 1) if x is not None else None for x in hv["series"]["ensemble"]],
                },
            }
            for hk, hv in raw_payload["horizons"].items()
        },
        "indicators": [
            {
                **{k: v for k, v in ind.items() if k != "series"},
                "series": [round(x, 2) if x is not None else None for x in ind["series"]],
            }
            for ind in raw_payload["indicators"]
        ],
    }


def build_html(output_paths: list[Path], mode: str = "pages") -> str:
    raw = json.loads(PAYLOAD_PATH.read_text())
    compact = build_compact_payload(raw)
    payload_js = json.dumps(compact, separators=(",", ":"))
    head_assets = PAGES_HEAD_ASSETS if mode == "pages" else ARTIFACT_HEAD_ASSETS
    theme_toggle = PAGES_THEME_TOGGLE_BTN if mode == "pages" else ""
    html = (
        HTML_TEMPLATE.replace("__HEAD_ASSETS__", head_assets)
        .replace("__THEME_TOGGLE__", theme_toggle)
        .replace("__DASHBOARD_PAYLOAD__", payload_js)
    )

    for out in output_paths:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(html, encoding="utf-8")
        if mode == "pages" and out.parent.name == "docs":
            (out.parent / ".nojekyll").write_text("", encoding="utf-8")
        logger.info(
            "Wrote self-contained dashboard [%s]: %s (%.1f KB)",
            mode,
            out,
            out.stat().st_size / 1024.0,
        )
    return html


def main() -> None:
    parser = argparse.ArgumentParser(description="Build S&P 500 50-Year Forecasting Dashboard HTML")
    parser.add_argument(
        "--mode",
        choices=["pages", "artifact"],
        default="pages",
        help="Build mode: 'pages' includes standalone dark/light theme & Tailwind CDN; 'artifact' uses host tokens",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Primary HTML output path (default: docs/index.html)",
    )
    parser.add_argument(
        "--extra-output",
        type=Path,
        default=None,
        help="Optional additional HTML output path",
    )
    args = parser.parse_args()
    targets = [args.output]
    if args.extra_output is not None:
        targets.append(args.extra_output)
    build_html(targets, mode=args.mode)


if __name__ == "__main__":
    main()
