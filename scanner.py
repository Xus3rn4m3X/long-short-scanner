#!/usr/bin/env python3
"""
Long/Short Consolidation Breakout/Breakdown Pullback Scanner.

Exact Python mirror of the thinkorswim (thinkScript) scanner rules:
  LONG  (Top Sketch):    Tight sideways consolidation -> breakout above boxHigh
                         -> pullback into [min_retrace_pct, max_retrace_pct] of breakout leg
                         while holding >= boxHigh - retest_tolerance_atr * ATR.
  SHORT (Bottom Sketch): Tight sideways consolidation -> breakdown below boxLow
                         -> bounce into [min_retrace_pct, max_retrace_pct] of breakdown leg
                         while holding <= boxLow + retest_tolerance_atr * ATR.

Outputs data.json for the GitHub Pages dashboard (index.html).
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
WATCHLIST_PATH = ROOT / "watchlist.txt"
OUTPUT_PATH = ROOT / "data.json"

# Scanner parameters (matching the thinkorswim scripts 1:1)
CONFIG: dict[str, Any] = {
    "consolidation_bars": 12,
    "atr_length": 14,
    "max_range_atr": 3.5,
    "max_drift_ratio": 0.60,
    "min_breakout_atr": 1.5,
    "max_setup_bars": 25,
    "min_retrace_pct": 35.0,
    "max_retrace_pct": 80.0,
    "retest_tolerance_atr": 0.25,
    "trigger_on_entry_only": False,  # Dashboard shows all active setups currently in the circle zone
}

# Timeframes scanned on every run: (key, yfinance interval, period, label)
TIMEFRAMES = [
    ("15m", "15m", "1mo", "15 Min"),
    ("1h", "60m", "3mo", "1 Hour"),
    ("1d", "1d", "1y", "Daily"),
]


def load_watchlist(path: Path = WATCHLIST_PATH) -> list[str]:
    tickers: list[str] = []
    seen: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip().upper()
        if not line or line in seen:
            continue
        # Yahoo Finance uses '-' instead of '.' for class shares like BRK-B
        tickers.append(line.replace(".", "-"))
        seen.add(line)
    return tickers


def compute_atr(df: pd.DataFrame, length: int) -> pd.Series:
    """Wilder's ATR matching thinkorswim ATR(length)."""
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    close = df["Close"].astype(float)
    prev_close = close.shift(1)
    tr = pd.concat(
        [
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    return tr.ewm(alpha=1.0 / length, min_periods=length, adjust=False).mean()


def _safe_float(val: float, digits: int = 2) -> float:
    return round(float(val), digits)


def _format_bar_time(ts: Any, tf_key: str) -> str:
    if isinstance(ts, pd.Timestamp):
        if tf_key == "1d":
            return ts.strftime("%Y-%m-%d")
        if ts.tzinfo is not None:
            ts = ts.tz_convert("America/New_York")
        return ts.strftime("%Y-%m-%d %H:%M ET")
    return str(ts)


def _build_sparkline(
    df: pd.DataFrame,
    bo_idx: int,
    consolidation_bars: int,
    side: str,
    box_high: float,
    box_low: float,
    extreme: float,
    extreme_idx: int,
) -> dict[str, Any]:
    """Return compact normalized OHLC close line + marker indices for SVG rendering."""
    start = max(0, bo_idx - consolidation_bars)
    seg = df.iloc[start:]
    closes = [round(float(x), 4) for x in seg["Close"].tolist()]
    highs = [round(float(x), 4) for x in seg["High"].tolist()]
    lows = [round(float(x), 4) for x in seg["Low"].tolist()]
    return {
        "closes": closes,
        "highs": highs,
        "lows": lows,
        "boxStart": 0,
        "boxEnd": int(bo_idx - start - 1),
        "boIdx": int(bo_idx - start),
        "extremeIdx": int(extreme_idx - start),
        "signalIdx": len(closes) - 1,
        "boxHigh": _safe_float(box_high, 4),
        "boxLow": _safe_float(box_low, 4),
        "extreme": _safe_float(extreme, 4),
        "side": side,
    }


def evaluate_ticker(
    symbol: str,
    df: pd.DataFrame,
    tf_key: str,
    cfg: dict[str, Any] = CONFIG,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """
    Evaluate the most recent bar of a ticker's OHLCV DataFrame.
    Returns (long_hit, short_hit); either or both may be None.
    """
    cb = int(cfg["consolidation_bars"])
    atr_len = int(cfg["atr_length"])
    max_range_atr = float(cfg["max_range_atr"])
    max_drift_ratio = float(cfg["max_drift_ratio"])
    min_bo_atr = float(cfg["min_breakout_atr"])
    max_setup = min(int(cfg["max_setup_bars"]), 40)
    min_ret = float(cfg["min_retrace_pct"]) / 100.0
    max_ret = float(cfg["max_retrace_pct"]) / 100.0
    tol_atr = float(cfg["retest_tolerance_atr"])
    entry_only = bool(cfg["trigger_on_entry_only"])

    if df is None or df.empty:
        return None, None

    df = df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["High", "Low", "Close"])
    min_bars = cb + atr_len + max_setup + 5
    if len(df) < max(cb + atr_len + 5, 35):
        return None, None
    _ = min_bars

    atr = compute_atr(df, atr_len).to_numpy(dtype=float)
    high = df["High"].to_numpy(dtype=float)
    low = df["Low"].to_numpy(dtype=float)
    close = df["Close"].to_numpy(dtype=float)
    volume = df["Volume"].fillna(0).to_numpy(dtype=float)
    n = len(df)

    # Precompute rolling consolidation box ending on previous bar [t-cb .. t-1]
    box_high = np.full(n, np.nan)
    box_low = np.full(n, np.nan)
    long_break_start = np.zeros(n, dtype=bool)
    short_break_start = np.zeros(n, dtype=bool)

    for t in range(cb, n):
        bh = float(np.max(high[t - cb : t]))
        bl = float(np.min(low[t - cb : t]))
        box_high[t] = bh
        box_low[t] = bl

    for t in range(cb + 1, n):
        a = atr[t]
        if not math.isfinite(a) or a <= 0:
            continue
        bh = box_high[t]
        bl = box_low[t]
        b_height = bh - bl
        if b_height <= 0:
            continue
        drift = abs(close[t - 1] - close[t - cb])
        tight = (b_height <= max_range_atr * a) and (drift <= max_drift_ratio * b_height)
        if not tight:
            continue
        if close[t] > bh and close[t - 1] <= box_high[t - 1]:
            long_break_start[t] = True
        if close[t] < bl and close[t - 1] >= box_low[t - 1]:
            short_break_start[t] = True

    def check_bar(t: int, side: str) -> dict[str, Any] | None:
        if t < cb + 2:
            return None
        flags = long_break_start if side == "long" else short_break_start
        bo_offset = 0
        for i in range(1, min(max_setup, t) + 1):
            if flags[t - i]:
                bo_offset = i
                break
        if bo_offset == 0:
            return None

        bo_idx = t - bo_offset
        bo_atr = atr[bo_idx]
        if not math.isfinite(bo_atr) or bo_atr <= 0:
            return None
        tol = tol_atr * bo_atr

        if side == "long":
            b_edge = box_high[bo_idx]
            slice_h = high[bo_idx:t]
            peak_rel = int(np.argmax(slice_h))
            peak = float(slice_h[peak_rel])
            extreme_idx = bo_idx + peak_rel
            move = peak - b_edge
            if move < min_bo_atr * bo_atr:
                return None
            if float(np.min(close[bo_idx : t + 1])) < b_edge - tol:
                return None
            if high[t] > peak:
                return None
            retrace = (peak - close[t]) / move
            if not (min_ret <= retrace <= max_ret):
                return None
            if close[t] < b_edge - tol:
                return None
            return {
                "boIdx": bo_idx,
                "boOffset": bo_offset,
                "boxHigh": float(box_high[bo_idx]),
                "boxLow": float(box_low[bo_idx]),
                "boxEdge": float(b_edge),
                "extreme": peak,
                "extremeIdx": extreme_idx,
                "moveATR": move / bo_atr,
                "retracePct": retrace * 100.0,
                "atr": float(bo_atr),
            }
        else:
            b_edge = box_low[bo_idx]
            slice_l = low[bo_idx:t]
            trough_rel = int(np.argmin(slice_l))
            trough = float(slice_l[trough_rel])
            extreme_idx = bo_idx + trough_rel
            move = b_edge - trough
            if move < min_bo_atr * bo_atr:
                return None
            if float(np.max(close[bo_idx : t + 1])) > b_edge + tol:
                return None
            if low[t] < trough:
                return None
            retrace = (close[t] - trough) / move
            if not (min_ret <= retrace <= max_ret):
                return None
            if close[t] > b_edge + tol:
                return None
            return {
                "boIdx": bo_idx,
                "boOffset": bo_offset,
                "boxHigh": float(box_high[bo_idx]),
                "boxLow": float(box_low[bo_idx]),
                "boxEdge": float(b_edge),
                "extreme": trough,
                "extremeIdx": extreme_idx,
                "moveATR": move / bo_atr,
                "retracePct": retrace * 100.0,
                "atr": float(bo_atr),
            }

    last_t = n - 1
    results: list[dict[str, Any] | None] = []
    for side in ("long", "short"):
        cur = check_bar(last_t, side)
        if cur is None:
            results.append(None)
            continue
        prev = check_bar(last_t - 1, side)
        fresh = prev is None
        if entry_only and not fresh:
            results.append(None)
            continue

        last_price = float(close[last_t])
        prev_price = float(close[last_t - 1]) if last_t >= 1 else last_price
        bar_chg_pct = ((last_price - prev_price) / prev_price * 100.0) if prev_price else 0.0
        dist_edge_pct = ((last_price - cur["boxEdge"]) / cur["boxEdge"] * 100.0) if cur["boxEdge"] else 0.0

        hit = {
            "symbol": symbol,
            "side": side,
            "fresh": fresh,
            "price": _safe_float(last_price),
            "barChangePct": _safe_float(bar_chg_pct),
            "boxHigh": _safe_float(cur["boxHigh"]),
            "boxLow": _safe_float(cur["boxLow"]),
            "boxEdge": _safe_float(cur["boxEdge"]),
            "extreme": _safe_float(cur["extreme"]),
            "moveATR": _safe_float(cur["moveATR"]),
            "retracePct": _safe_float(cur["retracePct"], 1),
            "distEdgePct": _safe_float(dist_edge_pct),
            "barsSinceBreak": int(cur["boOffset"]),
            "volume": int(volume[last_t]),
            "barTime": _format_bar_time(df.index[last_t], tf_key),
            "chart": _build_sparkline(
                df,
                cur["boIdx"],
                cb,
                side,
                cur["boxHigh"],
                cur["boxLow"],
                cur["extreme"],
                cur["extremeIdx"],
            ),
        }
        results.append(hit)

    return results[0], results[1]


def scan_timeframe(tickers: list[str], tf_key: str, interval: str, period: str, label: str) -> dict[str, Any]:
    import yfinance as yf

    print(f"[{tf_key}] Downloading {len(tickers)} tickers ({interval}, {period})...")
    raw = yf.download(
        tickers=tickers,
        interval=interval,
        period=period,
        group_by="ticker",
        auto_adjust=True,
        progress=False,
        threads=True,
    )

    longs: list[dict[str, Any]] = []
    shorts: list[dict[str, Any]] = []
    scanned = 0
    errors = 0

    for sym in tickers:
        try:
            if len(tickers) == 1:
                df = raw
            elif isinstance(raw.columns, pd.MultiIndex):
                if sym not in raw.columns.get_level_values(0):
                    errors += 1
                    continue
                df = raw[sym]
            else:
                df = raw
            if df is None or df.empty:
                errors += 1
                continue
            scanned += 1
            long_hit, short_hit = evaluate_ticker(sym, df, tf_key, CONFIG)
            if long_hit:
                longs.append(long_hit)
            if short_hit:
                shorts.append(short_hit)
        except Exception as exc:  # pragma: no cover - defensive batch guard
            errors += 1
            print(f"[{tf_key}] Skip {sym}: {exc}", file=sys.stderr)

    # Sort: fresh entries first, then closest to 50% (long) / 65% (short) midpoint
    longs.sort(key=lambda r: (not r["fresh"], abs(r["retracePct"] - 50.0), -r["moveATR"]))
    shorts.sort(key=lambda r: (not r["fresh"], abs(r["retracePct"] - 65.0), -r["moveATR"]))

    print(f"[{tf_key}] Scanned {scanned} tickers | Longs: {len(longs)} | Shorts: {len(shorts)} | Skipped: {errors}")
    return {
        "key": tf_key,
        "label": label,
        "interval": interval,
        "scanned": scanned,
        "skipped": errors,
        "longs": longs,
        "shorts": shorts,
    }


def main() -> int:
    tickers = load_watchlist()
    now_utc = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "title": "Long/Short Scanner",
        "updatedAt": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "refreshMinutes": 10,
        "watchlistCount": len(tickers),
        "config": CONFIG,
        "defaultTimeframe": "15m",
        "timeframes": {},
    }

    for tf_key, interval, period, label in TIMEFRAMES:
        payload["timeframes"][tf_key] = scan_timeframe(tickers, tf_key, interval, period, label)

    OUTPUT_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
