"""Causal, bar-by-bar walk-forward backtest utilities with Funnel Diagnostics.

Phase 1 Hardening:
  - Strict timeframe propagation (`timeframe` and `timeframe_minutes` validated via `normalize_timeframe`).
  - Causal macro separation (`Autonomous`, `EMA200_Direction`, `External_Begonya_Macro` via `CausalMacroTimeline`).
  - Unified config consistency (`config_hash` attached to results and every simulated trade).
  - Explicit `execution_model = "OHLC_BAR_SIMULATION"` on all backtest trade records.
"""
from __future__ import annotations

from typing import Any
import numpy as np
import pandas as pd

from stigma.config import compute_config_hash, load_research_config
from stigma.macro_gate import CausalMacroTimeline
from stigma.quant_engine import (
    run_kalman_filter_1d,
    yang_zhang_volatility,
)
from stigma.strategy_identity import build_strategy_identity, normalize_timeframe, VALID_TIMEFRAMES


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
    """Check if session is active for new entry and if Friday weekend exit is required."""
    if not isinstance(dt, pd.Timestamp):
        return True, False

    hour = dt.hour
    minute = dt.minute
    dow = dt.day_of_week  # 0=Monday, 4=Friday, 5=Saturday, 6=Sunday

    st = session_type.lower()
    if st == "all":
        return True, False

    is_crypto = (st in ("binance", "crypto"))

    if is_crypto:
        can_enter = (8 <= hour < 22)
        return can_enter, False
    else:
        if dow in (5, 6):
            return False, False

        if dow == 4:
            if hour > 21 or (hour == 21 and minute >= 30):
                return False, True
            if hour > 20 or (hour == 20 and minute >= 30):
                return False, False

        can_enter = (6 <= hour < 20)
        return can_enter, False


def _infer_frequency_minutes(index: pd.Index) -> int | None:
    if isinstance(index, pd.DatetimeIndex) and len(index) >= 3:
        diffs = index[1:min(len(index), 25)] - index[:min(len(index) - 1, 24)]
        med_sec = float(pd.Series(diffs).dt.total_seconds().median())
        med_min = int(round(med_sec / 60.0))
        if med_min in VALID_TIMEFRAMES.values():
            return med_min
    return None


def backtest(
    df: pd.DataFrame,
    *,
    spread: float = 0.0,
    commission: float = 0.0,
    slippage: float = 0.0,
    macro_bias: int | str = 0,
    macro_mode: str | None = None,
    external_macro_timeline: CausalMacroTimeline | None = None,
    symbol: str = "SIMULATED",
    source: str = "LOCAL",
    timeframe: str | None = None,
    timeframe_minutes: int | None = None,
    initial_capital: float = 10000.0,
    risk_per_trade_pct: float = 0.01,
    max_position_size: float = 10.0,
    tp_mode: str = "scale_out",
    session_type: str = "auto",
    adaptive_kalman: bool = True,
    strategy_mode: str = "BOTH",
    sl_cooldown_bars: int | None = None,
    config: dict[str, Any] | None = None,
    decision_provider=None,
) -> dict[str, Any]:
    """Same bounded decisions and OHLC position transitions as the paper scanner."""
    from stigma.decision import evaluate_closed_bar, MIN_BARS
    from stigma.position_engine import fill_next_open, advance_position, finish_position

    if timeframe is None and timeframe_minutes is None:
        inferred = _infer_frequency_minutes(df.index)
        tf_norm = normalize_timeframe(timeframe_minutes=inferred if inferred is not None else 15)
    else:
        tf_norm = normalize_timeframe(timeframe=timeframe, timeframe_minutes=timeframe_minutes)
    tf_min = VALID_TIMEFRAMES[tf_norm]

    if config is not None:
        cfg = config
        cfg_hash = compute_config_hash(cfg)
    else:
        loaded = load_research_config()
        cfg = loaded.data
        cfg_hash = loaded.config_hash

    eff_sl_cooldown = (
        int(cfg.get("risk", {}).get("sl_cooldown_bars", 4))
        if sl_cooldown_bars is None
        else int(sl_cooldown_bars)
    )
    min_bars = int(cfg.get("decision_window", {}).get("min_bars", MIN_BARS))
    model_ver = str(cfg.get("model_version", "stigma-phase1-v1"))

    if macro_mode is not None:
        eff_macro_mode_label = macro_mode
    elif str(macro_bias).lower() in ("dynamic", "ema200", "ema200_direction") or macro_bias == 999:
        eff_macro_mode_label = "EMA200_Direction"
    elif str(macro_bias).lower() in ("external", "external_begonya_macro", "begonya_macro"):
        eff_macro_mode_label = "External_Begonya_Macro"
    else:
        eff_macro_mode_label = "Autonomous"

    strat_ident = build_strategy_identity(
        symbol=symbol,
        timeframe=tf_norm,
        strategy_mode=strategy_mode,
        macro_mode=eff_macro_mode_label,
        source=source,
        model_version=model_ver,
        config_hash=cfg_hash,
    )

    f = prepare_features(df, adaptive_kalman=adaptive_kalman)
    n = len(f)
    trades = []
    position = None
    cooldown_until_ts = None
    eff_session = session_type
    if session_type == "auto":
        eff_session = "binance" if (f.index.day_of_week >= 5).any() else "mt5"
    funnel = dict.fromkeys([
        "bars_evaluated", "veto_session_hours", "veto_random_walk",
        "regime_ou_mr_bars", "regime_kalman_mom_bars", "passed_ou_halflife",
        "passed_yz_vol", "passed_zscore_setup", "passed_turn_and_candle",
        "rejected_high_cost_to_sl", "rejected_low_rr", "macro_no_data_bars",
        "macro_unknown_bars", "trades_opened"], 0)
    total_cost = spread + commission + slippage
    closes = f.close.to_numpy()
    times = f.index

    for i in range(min_bars - 1, n):
        candle = {k: float(f[k].iloc[i]) for k in ("open", "high", "low", "close")}
        candle["time"] = str(times[i])
        if position is not None:
            _, weekend = check_session_rules(times[i], eff_session)
            level = atr = 0.0
            if position.get("regime") == "KALMAN_MOMENTUM":
                prior = evaluate_closed_bar(
                    df.iloc[:i],
                    adaptive_kalman=adaptive_kalman,
                    cost_price=total_cost,
                    strategy_mode=strategy_mode,
                    macro_bias=macro_bias,
                    macro_mode=macro_mode,
                    external_macro_timeline=external_macro_timeline,
                    symbol=symbol,
                    session_type=eff_session,
                    timeframe=tf_norm,
                    timeframe_minutes=tf_min,
                    config=cfg,
                )
                level, atr = prior["kalman_level"], prior["atr"]
            closed = advance_position(
                position, candle, kalman_level=level, atr=atr,
                should_weekend_close=weekend, tp_mode=tp_mode, config=cfg,
            )
            if closed is not None:
                trades.append(closed)
                if eff_sl_cooldown > 0 and closed.get("exit_reason") in ("stop", "gap_stop"):
                    cooldown_until_ts = times[i] + pd.Timedelta(minutes=tf_min * eff_sl_cooldown)
                position = None
            continue
        if i == n - 1:
            continue
        decision = (
            decision_provider(i)
            if decision_provider is not None
            else evaluate_closed_bar(
                df.iloc[:i + 1],
                adaptive_kalman=adaptive_kalman,
                cost_price=total_cost,
                strategy_mode=strategy_mode,
                macro_bias=macro_bias,
                macro_mode=macro_mode,
                external_macro_timeline=external_macro_timeline,
                symbol=symbol,
                session_type=eff_session,
                timeframe=tf_norm,
                timeframe_minutes=tf_min,
                config=cfg,
            )
        )
        funnel["bars_evaluated"] += 1
        m_res = decision.get("macro_resolution") or {}
        if m_res.get("status") == "NO_DATA":
            funnel["macro_no_data_bars"] += 1
        elif m_res.get("status") == "UNKNOWN":
            funnel["macro_unknown_bars"] += 1

        reason = decision["reason"]
        label = decision["regime"]["label"]
        if reason == "SESSION_CLOSED":
            funnel["veto_session_hours"] += 1
        if reason == "RANDOM_WALK_VETO":
            funnel["veto_random_walk"] += 1
        if label == "OU_MEAN_REVERSION":
            funnel["regime_ou_mr_bars"] += 1
            if np.isfinite(decision["half_life"]):
                funnel["passed_ou_halflife"] += 1
        if label == "KALMAN_MOMENTUM":
            funnel["regime_kalman_mom_bars"] += 1
            if reason != "YZ_VOL_NOT_EXPANDING":
                funnel["passed_yz_vol"] += 1
        if reason in ("SUCCESS", "HIGH_COST_TO_SL", "LOW_RR"):
            funnel["passed_zscore_setup"] += 1
            funnel["passed_turn_and_candle"] += 1
        if reason == "HIGH_COST_TO_SL":
            funnel["rejected_high_cost_to_sl"] += 1
        if reason == "LOW_RR":
            funnel["rejected_low_rr"] += 1
        sig = decision["signal"]
        if sig is not None and cooldown_until_ts is not None and times[i] <= cooldown_until_ts:
            sig = None
        if sig is not None:
            fill = {"open": float(f.open.iloc[i + 1]), "time": str(times[i + 1])}
            position = fill_next_open(sig, fill, cost_price=total_cost)
            risk = position["initial_risk"]
            position["units"] = (
                float(min(initial_capital * risk_per_trade_pct / risk, max_position_size))
                if risk > 1e-12
                else 1.0
            )
            position["signal_time"] = str(times[i])
            position["strategy_id"] = strat_ident.strategy_id
            position["symbol"] = strat_ident.symbol
            position["timeframe"] = strat_ident.timeframe
            position["strategy_mode"] = strat_ident.strategy_mode
            position["macro_mode"] = strat_ident.macro_mode
            position["config_hash"] = cfg_hash
            position["execution_model"] = "OHLC_BAR_SIMULATION"
            funnel["trades_opened"] += 1

    if position is not None:
        trades.append(finish_position(position, float(closes[-1]), "end_of_data", times[-1]))

    trade_columns = [
        "strategy_id", "symbol", "timeframe", "strategy_mode", "macro_mode",
        "config_hash", "execution_model",
        "side", "entry", "stop_loss", "tp1", "tp2", "max_hold_bars", "regime",
        "hurst", "variance_ratio", "half_life", "risk", "initial_risk", "units",
        "tp1_hit", "tp1_exit_price", "tp1_exit_bar", "signal_time", "entry_time", "bars",
        "exit", "gross_pnl_unit", "net_pnl_unit", "net_pnl", "gross_r", "net_r", "return_r",
        "exit_reason", "exit_time",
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

    base_meta = {
        "strategy_id": strat_ident.strategy_id,
        "timeframe": tf_norm,
        "timeframe_minutes": tf_min,
        "strategy_mode": strategy_mode,
        "macro_mode": strat_ident.macro_mode,
        "config_hash": cfg_hash,
        "execution_model": "OHLC_BAR_SIMULATION",
    }

    if t.empty:
        return {
            **base_meta,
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
    sharpe = float(np.mean(r_multiples) / std_r * np.sqrt(252 * (1440 // tf_min))) if std_r > 0 else 0.0

    return {
        **base_meta,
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
        "by_regime": by_regime,
        "trades_frame": t,
        "funnel_counts": funnel,
    }
