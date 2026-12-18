"""One bounded closed-bar calculation for offline and paper decisions.

350 is the existing scanner's requested history, 150 its minimum history.
Never pass a full-series Kalman/EMA state into this interface.

Phase 1 Integrity Guarantees:
- Timeframe Propagation (Defect B): `timeframe` and `timeframe_minutes` are strictly
  normalized and propagated into `evaluate_stigma_trigger(..., timeframe=tf_norm)` so
  M15 never silently falls back to H1's `dynamic_time_stop`.
- Macro Causality (Defect C): Separates `Autonomous`, `EMA200_Direction` (internal
  price-derived directional filter), and `External_Begonya_Macro` (causal external
  snapshot timeline requiring `macro_timestamp <= decision_timestamp`, returning
  explicit `NO_DATA` / `UNKNOWN` when absent).
- Config Consistency (Defect F): Reads active econometric window/thresholds from
  `configs/research.json` and attaches `config_hash` to every decision.
"""
from __future__ import annotations

import hashlib
from typing import Any
import numpy as np
import pandas as pd

from stigma.config import compute_config_hash, load_research_config
from stigma.macro_gate import CausalMacroTimeline, MacroResolution, resolve_causal_macro
from stigma.quant_engine import calculate_hurst_vr, estimate_ou_half_life, evaluate_stigma_trigger
from stigma.strategy_identity import normalize_timeframe, VALID_TIMEFRAMES

WINDOW_BARS = 350
MIN_BARS = 150


def prepare_decision_window(history, *, adaptive_kalman=True, window_bars: int = WINDOW_BARS):
    from stigma.backtest_engine import prepare_features
    if not history.index.is_monotonic_increasing or history.index.has_duplicates:
        raise ValueError("Decision history must be unique and increasing")
    return prepare_features(history.iloc[-int(window_bars):], adaptive_kalman=adaptive_kalman)


def _resolve_macro_for_bar(
    *,
    macro_bias: int | str,
    macro_mode: str | None,
    external_macro_timeline: CausalMacroTimeline | None,
    symbol: str,
    decision_time: Any,
    close_price: float,
    ema_200_price: float,
) -> MacroResolution:
    if macro_mode is not None:
        return resolve_causal_macro(
            macro_mode=macro_mode,
            decision_time=decision_time,
            symbol=symbol,
            close_price=close_price,
            ema_200_price=ema_200_price,
            external_timeline=external_macro_timeline,
            static_macro_bias=int(macro_bias) if isinstance(macro_bias, int) and macro_bias in (-1, 0, 1) else None,
        )

    # Legacy `macro_bias` argument normalization (explicitly distinguished)
    if str(macro_bias).lower() in ("dynamic", "ema200", "ema200_direction") or macro_bias == 999:
        return resolve_causal_macro(
            macro_mode="EMA200_Direction",
            decision_time=decision_time,
            symbol=symbol,
            close_price=close_price,
            ema_200_price=ema_200_price,
        )
    if str(macro_bias).lower() in ("external", "external_begonya_macro", "begonya_macro"):
        return resolve_causal_macro(
            macro_mode="External_Begonya_Macro",
            decision_time=decision_time,
            symbol=symbol,
            external_timeline=external_macro_timeline,
        )
    return resolve_causal_macro(
        macro_mode="Autonomous",
        decision_time=decision_time,
        symbol=symbol,
        static_macro_bias=int(macro_bias),
    )


def evaluate_feature_window(
    f,
    *,
    cost_price: float = 0.0,
    strategy_mode: str = "OU_ONLY",
    macro_bias: int | str = 0,
    macro_mode: str | None = None,
    external_macro_timeline: CausalMacroTimeline | None = None,
    symbol: str = "",
    session_type: str = "binance",
    timeframe: str | None = None,
    timeframe_minutes: int | None = None,
    config: dict[str, Any] | None = None,
):
    """Evaluate only the final closed bar. Entry is at its next bar open.

    Session eligibility uses that next open's timestamp, available causally.
    Fingerprint includes every numerical trigger input, not just the side.
    """
    from stigma.backtest_engine import check_session_rules

    # Strict timeframe propagation: if neither is passed, default explicitly to H1 (60m)
    # ONLY for backward-compatible unit callers; if either or both are passed, validate strictly!
    if timeframe is None and timeframe_minutes is None:
        tf_norm = "H1"
        tf_min = 60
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

    dw_cfg = cfg.get("decision_window", {})
    min_bars = int(dw_cfg.get("min_bars", MIN_BARS))
    ou_bars = int(dw_cfg.get("ou_regression_bars", 120))
    h_win = int(cfg.get("hurst_window", 100))

    cols = [
        "open", "high", "low", "close", "atr14", "kalman_level",
        "kalman_velocity", "innovation_std", "z_k", "sigma_yz",
        "sigma_yz_median50", "ema_200",
    ]
    arrays = {c: f[c].to_numpy(dtype=float) for c in cols}
    digest = hashlib.sha256()
    for c in cols:
        digest.update(np.asarray(arrays[c], dtype="<f8").tobytes())

    decision_bar_ts = f.index[-1] if len(f) > 0 else None
    decision_close_ts = (
        decision_bar_ts + pd.Timedelta(minutes=tf_min)
        if isinstance(decision_bar_ts, pd.Timestamp)
        else decision_bar_ts
    )

    macro_res = _resolve_macro_for_bar(
        macro_bias=macro_bias,
        macro_mode=macro_mode,
        external_macro_timeline=external_macro_timeline,
        symbol=symbol,
        decision_time=decision_close_ts,
        close_price=float(arrays["close"][-1]) if len(f) > 0 else float("nan"),
        ema_200_price=float(arrays["ema_200"][-1]) if len(f) > 0 else float("nan"),
    )

    result: dict[str, Any] = {
        "signal": None,
        "reason": "INSUFFICIENT_DATA",
        "input_sha256": digest.hexdigest(),
        "config_hash": cfg_hash,
        "timeframe": tf_norm,
        "timeframe_minutes": tf_min,
        "macro_resolution": macro_res.to_dict(),
        "regime": {"label": "INSUFFICIENT_DATA", "hurst": float("nan"), "variance_ratio": float("nan")},
        "half_life": float("nan"),
        "kalman_level": float(arrays["kalman_level"][-1]),
        "atr": float(arrays["atr14"][-1]),
        "z_score": float(arrays["z_k"][-1]),
    }
    if len(f) < min_bars:
        return result

    c = arrays["close"]
    levels = arrays["kalman_level"]
    reg = calculate_hurst_vr(np.log(c[-h_win:]), window=h_win, config=cfg)
    result["regime"] = {"label": reg.label, "hurst": reg.hurst, "variance_ratio": reg.variance_ratio}
    ou = estimate_ou_half_life(c[-ou_bars:] - levels[-ou_bars:], config=cfg)
    result["ou"] = ou
    result["half_life"] = ou["half_life"] if ou["valid"] else float("nan")

    next_time = f.index[-1] + pd.Timedelta(minutes=tf_min)
    can_enter, _ = check_session_rules(next_time, session_type)
    if not can_enter:
        result["reason"] = "SESSION_CLOSED"
        return result
    if reg.label == "RANDOM_WALK_VETO":
        result["reason"] = "RANDOM_WALK_VETO"
        return result
    mode = strategy_mode.upper()
    if (mode == "OU_ONLY" and reg.label != "OU_MEAN_REVERSION") or (
        mode == "MOM_ONLY" and reg.label != "KALMAN_MOMENTUM"
    ):
        result["reason"] = "STRATEGY_MODE_VETO"
        return result
    if reg.label == "OU_MEAN_REVERSION" and not ou["valid"]:
        result["reason"] = "OU_HALFLIFE_OUT_OF_BOUNDS"
        return result
    if reg.label not in ("OU_MEAN_REVERSION", "KALMAN_MOMENTUM"):
        result["reason"] = "NO_EDGE"
        return result

    sig, reason = evaluate_stigma_trigger(
        regime=reg.label,
        hurst=reg.hurst,
        variance_ratio=reg.variance_ratio,
        half_life=result["half_life"],
        z_score=arrays["z_k"],
        level=levels,
        velocity=arrays["kalman_velocity"],
        innovation_std=arrays["innovation_std"],
        atr=arrays["atr14"],
        open_=arrays["open"],
        close=c,
        high_=arrays["high"],
        low_=arrays["low"],
        ema_200=arrays["ema_200"],
        macro_bias=macro_res.bias,
        cost_price=cost_price,
        sigma_yz=arrays["sigma_yz"][-1],
        sigma_yz_median=arrays["sigma_yz_median50"][-1],
        strategy_mode=strategy_mode,
        return_reason=True,
        timeframe=tf_norm,
        config=cfg,
    )
    if sig is not None:
        sig["macro_mode"] = macro_res.macro_mode
        sig["macro_source_type"] = macro_res.macro_source_type
        sig["macro_status"] = macro_res.status
        sig["macro_timestamp"] = macro_res.macro_timestamp
    result.update(signal=sig, reason=reason)
    return result


def evaluate_closed_bar(history, *, adaptive_kalman=True, return_window=False, config: dict[str, Any] | None = None, **kwargs):
    eff_cfg = config if config is not None else load_research_config().data
    w_bars = int(eff_cfg.get("decision_window", {}).get("window_bars", WINDOW_BARS))
    f = prepare_decision_window(history, adaptive_kalman=adaptive_kalman, window_bars=w_bars)
    decision = evaluate_feature_window(f, config=eff_cfg, **kwargs)
    return (decision, f) if return_window else decision
