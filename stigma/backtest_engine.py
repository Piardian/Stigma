"""Causal, bar-by-bar walk-forward backtest utilities with Funnel Diagnostics.

Features:
  - Adaptive 2-state Kalman Filter with dynamic variance scaling.
  - Relaxed double-fractal regime classification (Hurst + Lo-MacKinlay VR).
  - Net R:R Gate: Pre-trade evaluation of effective entry, relocation of close TP1 (min 1.15 R),
    and rejection of unfavorable geometries (TP2 < 1.6 R).
  - Cost-to-SL Protection: Rejects trades where cost exceeds 25% of stop-loss distance.
  - Institutional Session & Weekend Guard: Active trading hours (London/NY, Crypto windows)
    with Friday evening entry veto and weekend forced close.
  - Complete Funnel Diagnostics (funnel_counts) tracking bar-by-bar filtration.
"""
from __future__ import annotations
from typing import Any
import numpy as np
import pandas as pd
from stigma.quant_engine import (
    run_kalman_filter_1d,
    yang_zhang_volatility,
)

def atr14(df: pd.DataFrame) -> np.ndarray:
    """14-period standard Average True Range (causal rolling SMA)."""
    prev = df["close"].shift(1)
    tr = pd.concat([
        (df["high"] - df["low"]).abs(),
        (df["high"] - prev).abs(),
        (df["low"] - prev).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(14, min_periods=14).mean().to_numpy()

def prepare_features(df: pd.DataFrame, *, adaptive_kalman: bool = True) -> pd.DataFrame:
    """Precompute causal features: ATR14, Yang-Zhang sigma, 50-bar median YZ, Adaptive Kalman state."""
    required = {"open", "high", "low", "close"}
    if not required.issubset(df.columns):
        raise ValueError(f"Missing required OHLC columns: {required - set(df.columns)}")

    out = df.copy().sort_index()
    if out.index.has_duplicates:
        raise ValueError("Duplicate timestamps detected in price index")

    arr = out[["open", "high", "low", "close"]].to_numpy(dtype=float)
    if not np.isfinite(arr).all():
        raise ValueError("Non-finite values (NaN / Inf) found in OHLC prices")
    if (arr <= 0).any():
        raise ValueError("OHLC prices must be strictly positive")

    # Geometry verification
    o, h, l, c = arr[:, 0], arr[:, 1], arr[:, 2], arr[:, 3]
    if (h < l).any() or (h < o).any() or (h < c).any() or (l > o).any() or (l > c).any():
        raise ValueError("Corrupt bar geometry: High must be >= Low, Open, Close")

    out["atr14"] = atr14(out)
    out["sigma_yz"] = yang_zhang_volatility(o, h, l, c)
    out["sigma_yz_median50"] = out["sigma_yz"].rolling(50, min_periods=20).median()

    k = run_kalman_filter_1d(c, out["atr14"].to_numpy(), adaptive=adaptive_kalman)
    out["kalman_level"] = k.level
    out["kalman_velocity"] = k.velocity
    out["innovation_std"] = k.innovation_std
    out["z_k"] = k.z_score
    out["rolling_spread_std"] = pd.Series(c - k.level, index=out.index).rolling(60, min_periods=20).std()
    out["ema_200"] = out["close"].ewm(span=200, adjust=False).mean()

    return out

def check_session_rules(
    dt: pd.Timestamp,
    session_type: str = "auto",
) -> tuple[bool, bool]:
    """Check if session is active for new entry and if Friday weekend exit is required.

    Returns:
      (can_enter, should_force_close_weekend)
    """
    if not isinstance(dt, pd.Timestamp):
        return True, False

    hour = dt.hour
    minute = dt.minute
    dow = dt.dayofweek  # 0=Monday, 4=Friday, 5=Saturday, 6=Sunday

    st = session_type.lower()
    if st == "all":
        return True, False

    is_crypto = (st in ("binance", "crypto"))

    if is_crypto:
        # Binance active hours: 08:00 - 22:00 UTC (high liquidity window)
        can_enter = (8 <= hour < 22)
        return can_enter, False
    else:
        # MT5 (Forex, Metals, Indices): London & NY sessions 06:00 - 20:00 UTC
        # Weekend: Saturday / Sunday closed
        if dow in (5, 6):
            return False, False

        # Friday restrictions:
        # After 20:30 UTC: no new entries
        # After 21:30 UTC: force close open positions before weekend
        if dow == 4:
            if hour > 21 or (hour == 21 and minute >= 30):
                return False, True
            if hour > 20 or (hour == 20 and minute >= 30):
                return False, False

        can_enter = (6 <= hour < 20)
        return can_enter, False

def backtest(
    df: pd.DataFrame,
    *,
    spread: float = 0.0,
    commission: float = 0.0,
    slippage: float = 0.0,
    macro_bias: int = 0,
    timeframe_minutes: int = 15,
    initial_capital: float = 10000.0,
    risk_per_trade_pct: float = 0.01,
    max_position_size: float = 10.0,
    tp_mode: str = "scale_out",
    session_type: str = "auto",
    adaptive_kalman: bool = True,
    strategy_mode: str = "BOTH",
    sl_cooldown_bars: int = 4,
    decision_provider=None,
) -> dict[str, Any]:
    """Same bounded decisions and OHLC position transitions as the paper scanner.

    decision_provider is an optional precomputed closed-bar decision callback for
    research replay. Default always calculates on the canonical 350-bar window.
    No signal is accepted on the last bar without a following fill bar.
    """
    from stigma.decision import evaluate_closed_bar, MIN_BARS
    from stigma.position_engine import fill_next_open, advance_position, finish_position
    f = prepare_features(df, adaptive_kalman=adaptive_kalman)
    n = len(f)
    trades = []
    position = None
    cooldown_until_ts = None
    eff_session = session_type
    if session_type == "auto":
        eff_session = "binance" if (f.index.dayofweek >= 5).any() else "mt5"
    funnel = dict.fromkeys([
        "bars_evaluated", "veto_session_hours", "veto_random_walk",
        "regime_ou_mr_bars", "regime_kalman_mom_bars", "passed_ou_halflife",
        "passed_yz_vol", "passed_zscore_setup", "passed_turn_and_candle",
        "rejected_high_cost_to_sl", "rejected_low_rr", "trades_opened"], 0)
    total_cost = spread + commission + slippage
    closes = f.close.to_numpy()
    times = f.index
    for i in range(MIN_BARS - 1, n):
        candle = {k: float(f[k].iloc[i]) for k in ('open', 'high', 'low', 'close')}
        candle['time'] = str(times[i])
        if position is not None:
            _, weekend = check_session_rules(times[i], eff_session)
            level = atr = 0.0
            if position.get('regime') == 'KALMAN_MOMENTUM':
                prior = evaluate_closed_bar(df.iloc[:i], adaptive_kalman=adaptive_kalman,
                    cost_price=total_cost, strategy_mode=strategy_mode, macro_bias=macro_bias,
                    session_type=eff_session, timeframe_minutes=timeframe_minutes)
                level, atr = prior['kalman_level'], prior['atr']
            closed = advance_position(position, candle, kalman_level=level, atr=atr,
                                      should_weekend_close=weekend, tp_mode=tp_mode)
            if closed is not None:
                trades.append(closed)
                if sl_cooldown_bars > 0 and closed.get("exit_reason") in ("stop", "gap_stop"):
                    cooldown_until_ts = times[i] + pd.Timedelta(minutes=timeframe_minutes * sl_cooldown_bars)
                position = None
            continue
        if i == n - 1:
            continue
        decision = (decision_provider(i) if decision_provider is not None else
            evaluate_closed_bar(df.iloc[:i+1], adaptive_kalman=adaptive_kalman,
                cost_price=total_cost, strategy_mode=strategy_mode, macro_bias=macro_bias,
                session_type=eff_session, timeframe_minutes=timeframe_minutes))
        funnel['bars_evaluated'] += 1
        reason = decision['reason']; label = decision['regime']['label']
        if reason == 'SESSION_CLOSED': funnel['veto_session_hours'] += 1
        if reason == 'RANDOM_WALK_VETO': funnel['veto_random_walk'] += 1
        if label == 'OU_MEAN_REVERSION':
            funnel['regime_ou_mr_bars'] += 1
            if np.isfinite(decision['half_life']): funnel['passed_ou_halflife'] += 1
        if label == 'KALMAN_MOMENTUM':
            funnel['regime_kalman_mom_bars'] += 1
            if reason != 'YZ_VOL_NOT_EXPANDING': funnel['passed_yz_vol'] += 1
        if reason in ('SUCCESS', 'HIGH_COST_TO_SL', 'LOW_RR'):
            funnel['passed_zscore_setup'] += 1; funnel['passed_turn_and_candle'] += 1
        if reason == 'HIGH_COST_TO_SL': funnel['rejected_high_cost_to_sl'] += 1
        if reason == 'LOW_RR': funnel['rejected_low_rr'] += 1
        sig = decision['signal']
        if sig is not None and cooldown_until_ts is not None and times[i] <= cooldown_until_ts:
            sig = None
        if sig is not None:
            fill = {'open': float(f.open.iloc[i+1]), 'time': str(times[i+1])}
            position = fill_next_open(sig, fill, cost_price=total_cost)
            risk = position['initial_risk']
            position['units'] = float(min(initial_capital * risk_per_trade_pct / risk,
                                         max_position_size)) if risk > 1e-12 else 1.0
            position['signal_time'] = str(times[i])
            funnel['trades_opened'] += 1
    if position is not None:
        trades.append(finish_position(position, float(closes[-1]), 'end_of_data', times[-1]))

    trade_columns = [
        "side", "entry", "stop_loss", "tp1", "tp2", "max_hold_bars", "regime",
        "hurst", "variance_ratio", "half_life", "risk", "initial_risk", "units",
        "tp1_hit", "tp1_exit_price", "tp1_exit_bar", "entry_time", "bars",
        "exit", "gross_pnl_unit", "net_pnl_unit", "net_pnl", "return_r",
        "exit_reason", "exit_time"
    ]
    t = pd.DataFrame(trades) if trades else pd.DataFrame(columns=trade_columns)

    by_regime: dict[str, Any] = {}
    for reg in ["OU_MEAN_REVERSION", "KALMAN_MOMENTUM"]:
        sub_t = t.loc[t.regime == reg] if (not t.empty and "regime" in t.columns) else pd.DataFrame()
        if sub_t.empty:
            by_regime[reg] = {
                "trades": 0,
                "win_rate": 0.0,
                "profit_factor": 0.0,
                "net_pnl": 0.0,
            }
        else:
            w = sub_t.loc[sub_t.net_pnl > 0, "net_pnl"].sum()
            l = -sub_t.loc[sub_t.net_pnl < 0, "net_pnl"].sum()
            pf_reg = float(w / l) if l > 0 else (float("inf") if w > 0 else 0.0)
            by_regime[reg] = {
                "trades": int(len(sub_t)),
                "win_rate": float((sub_t.net_pnl > 0).mean()),
                "profit_factor": pf_reg,
                "net_pnl": float(sub_t.net_pnl.sum()),
            }

    if t.empty:
        return {
            "trades": 0,
            "win_rate": 0.0,
            "profit_factor": 0.0,
            "net_pnl": 0.0,
            "avg_r": 0.0,
            "expectancy": 0.0,
            "max_drawdown": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_ratio": 0.0,
            "avg_trade_bars": 0.0,
            "long_trades": 0,
            "short_trades": 0,
            "strategy_mode": strategy_mode,
            "by_regime": by_regime,
            "trades_frame": t,
            "funnel_counts": funnel,
        }

    wins = t.loc[t.net_pnl > 0, "net_pnl"].sum()
    losses = -t.loc[t.net_pnl < 0, "net_pnl"].sum()
    pf = float(wins / losses) if losses > 0 else float("inf") if wins > 0 else 0.0

    cum_pnl = t.net_pnl.cumsum()
    peak = cum_pnl.cummax()
    drawdowns = peak - cum_pnl
    max_dd = float(drawdowns.max())
    max_dd_pct = float((drawdowns / (initial_capital + peak).clip(lower=1.0)).max())

    r_multiples = t.return_r.to_numpy()
    std_r = float(np.std(r_multiples, ddof=1)) if len(r_multiples) > 1 else 0.0
    sharpe = float(np.mean(r_multiples) / std_r * np.sqrt(252 * (1440 // timeframe_minutes))) if std_r > 0 else 0.0

    return {
        "trades": len(t),
        "win_rate": float((t.net_pnl > 0).mean()),
        "profit_factor": pf,
        "net_pnl": float(t.net_pnl.sum()),
        "avg_r": float(np.mean(r_multiples)),
        "expectancy": float(t.net_pnl.mean()),
        "max_drawdown": max_dd,
        "max_drawdown_pct": max_dd_pct,
        "sharpe_ratio": sharpe,
        "avg_trade_bars": float(t.bars.mean()),
        "long_trades": int((t.side == "LONG").sum()),
        "short_trades": int((t.side == "SHORT").sum()),
        "strategy_mode": strategy_mode,
        "by_regime": by_regime,
        "trades_frame": t,
        "funnel_counts": funnel,
    }
