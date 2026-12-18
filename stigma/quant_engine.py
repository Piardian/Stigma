"""Price-only statistical features and econometric quant research engine.

All signal functions consume chronological, closed-bar data.
Tick volume and trade volume are retained strictly for broker/exchange telemetry
and are NEVER used as statistical features in signal generation.
All active econometric thresholds are read from the unified `configs/research.json`
via `stigma.config.load_research_config` to prevent config/code drift.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
import numpy as np
import pandas as pd

from stigma.config import load_research_config
from stigma.strategy_identity import normalize_timeframe


@dataclass
class Regime:
    hurst: float
    variance_ratio: float
    label: str


@dataclass
class KalmanResult:
    level: np.ndarray
    velocity: np.ndarray
    innovation_std: np.ndarray
    z_score: np.ndarray


def _resolve_cfg(config: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
    if config is not None:
        from stigma.config import compute_config_hash
        return config, compute_config_hash(config)
    loaded = load_research_config()
    return loaded.data, loaded.config_hash


def calculate_hurst_vr(
    log_prices,
    window: int | None = None,
    lags: tuple[int, ...] | None = None,
    vr_lag: int | None = None,
    multi_lag_vr: bool | None = None,
    config: dict[str, Any] | None = None,
) -> Regime:
    """Estimate Hurst exponent from lagged-difference variance scaling and Lo-MacKinlay VR.

    Thresholds and default window/lags are governed by `configs/research.json`.
    """
    cfg, _ = _resolve_cfg(config)
    eff_window = int(cfg["hurst_window"]) if window is None else int(window)
    eff_lags = tuple(int(x) for x in cfg["hurst_lags"]) if lags is None else tuple(int(x) for x in lags)
    eff_vr_lag = int(cfg.get("vr_lag", 2)) if vr_lag is None else int(vr_lag)
    eff_multi_vr = bool(cfg.get("multi_lag_vr", False)) if multi_lag_vr is None else bool(multi_lag_vr)

    rw_cfg = cfg["random_walk_veto"]
    mr_cfg = cfg["mean_reversion"]
    mom_cfg = cfg["momentum"]

    rw_h_min = float(rw_cfg["hurst_min"])
    rw_h_max = float(rw_cfg["hurst_max"])
    rw_vr_min = float(rw_cfg["vr_min"])
    rw_vr_max = float(rw_cfg["vr_max"])

    mr_h_strict = float(mr_cfg["hurst_strict_max"])
    mr_h_combo = float(mr_cfg["hurst_combo_max"])
    mr_vr_combo = float(mr_cfg["variance_ratio_combo_max"])

    mom_h_strict = float(mom_cfg["hurst_strict_min"])
    mom_h_combo = float(mom_cfg["hurst_combo_min"])
    mom_vr_combo = float(mom_cfg["variance_ratio_combo_min"])

    y = np.asarray(log_prices, dtype=float)
    if y.ndim != 1 or eff_window < 32 or len(y) < eff_window:
        return Regime(float("nan"), float("nan"), "INSUFFICIENT_DATA")

    sub = y[-eff_window:]
    if not np.isfinite(sub).all():
        return Regime(float("nan"), float("nan"), "INSUFFICIENT_DATA")

    taus = np.asarray([int(t) for t in eff_lags if 2 <= int(t) < eff_window // 2])
    if len(taus) < 2:
        return Regime(float("nan"), float("nan"), "INSUFFICIENT_DATA")

    # Lagged variance scaling
    variances = np.array([np.var(sub[t:] - sub[:-t], ddof=1) for t in taus])
    good = np.isfinite(variances) & (variances > 1e-14)
    if good.sum() < 2:
        return Regime(float("nan"), float("nan"), "INSUFFICIENT_DATA")

    # Fast closed-form OLS when all 4 standard lags are valid
    if good.sum() == len(taus) and len(taus) == 4 and np.array_equal(taus, [2, 4, 8, 16]):
        inv_denom = 1.0 / (5.0 * np.log(2.0))
        ln_vars = np.log(variances)
        slope = (-1.5 * ln_vars[0] - 0.5 * ln_vars[1] + 0.5 * ln_vars[2] + 1.5 * ln_vars[3]) * inv_denom
    else:
        slope = np.polyfit(np.log(taus[good]), np.log(variances[good]), 1)[0]
    hurst = float(np.clip(slope / 2.0, 0.0, 1.0))

    # Lo-MacKinlay Variance Ratio
    r = np.diff(sub)
    q = int(eff_vr_lag if eff_vr_lag >= 2 else taus[0])
    if len(r) <= q + 2 or np.var(r, ddof=1) <= 1e-14:
        return Regime(hurst, float("nan"), "INSUFFICIENT_DATA")

    centered = r - np.mean(r)
    gamma0 = np.dot(centered, centered) / len(r)
    if gamma0 <= 1e-14 or not np.isfinite(gamma0):
        return Regime(hurst, float("nan"), "INSUFFICIENT_DATA")

    if eff_multi_vr:
        vrs = []
        for q_lag in (2, 4, 8):
            if len(r) > q_lag + 2:
                covs = [np.dot(centered[k:], centered[:-k]) / len(r) for k in range(1, q_lag)]
                vrs.append(1.0 + 2.0 * sum((1.0 - k / q_lag) * (covs[k - 1] / gamma0) for k in range(1, q_lag)))
        vr = float(np.mean(vrs)) if vrs else float("nan")
    else:
        autocovs = [np.dot(centered[k:], centered[:-k]) / len(r) for k in range(1, q)]
        vr = 1.0 + 2.0 * sum((1.0 - k / q) * (autocovs[k - 1] / gamma0) for k in range(1, q))
        vr = float(vr)

    if not (np.isfinite(hurst) and np.isfinite(vr)):
        label = "INSUFFICIENT_DATA"
    elif rw_h_min <= hurst <= rw_h_max and rw_vr_min <= vr <= rw_vr_max:
        label = "RANDOM_WALK_VETO"
    elif hurst < mr_h_strict or (hurst < mr_h_combo and vr < mr_vr_combo):
        label = "OU_MEAN_REVERSION"
    elif hurst > mom_h_strict or (hurst > mom_h_combo and vr > mom_vr_combo):
        label = "KALMAN_MOMENTUM"
    else:
        label = "NO_EDGE"

    return Regime(hurst, vr, label)


def run_kalman_filter_1d(
    prices,
    atr,
    process_noise: float = 1e-4,
    measurement_noise: float = 1e-3,
    adaptive: bool = True,
) -> KalmanResult:
    """Adaptive heavy-line or static constant-velocity two-state Kalman filter, O(N), causal."""
    p = np.asarray(prices, dtype=float)
    a = np.broadcast_to(np.asarray(atr, dtype=float), p.shape)
    n = len(p)
    level = np.full(n, np.nan)
    velocity = np.full(n, np.nan)
    std = np.full(n, np.nan)
    z = np.full(n, np.nan)

    if n == 0:
        return KalmanResult(level, velocity, std, z)

    finite = np.flatnonzero(np.isfinite(p) & (p > 0))
    if len(finite) == 0:
        return KalmanResult(level, velocity, std, z)

    i0 = int(finite[0])
    x0 = float(p[i0])
    x1 = 0.0

    if adaptive:
        ai0 = a[i0] if (np.isfinite(a[i0]) and a[i0] > 0) else 0.001 * x0
        r_init = max(ai0 ** 2, 1e-12)
        c00 = r_init
        c01 = 0.0
        c11 = r_init
    else:
        c00 = 1.0
        c01 = 0.0
        c11 = 1.0

    level[i0] = x0
    velocity[i0] = 0.0
    std[i0] = np.sqrt(c00)
    z[i0] = 0.0

    for i in range(i0 + 1, n):
        pi = p[i]
        ai = a[i]

        if adaptive:
            sig_i = ai if (np.isfinite(ai) and ai > 0) else (a[i - 1] if (np.isfinite(a[i - 1]) and a[i - 1] > 0) else 1e-4)
            r_val = max(sig_i ** 2, 1e-12)
            q_val = 0.0005 * r_val
            q00 = 0.25 * q_val
            q01 = 0.5 * q_val
            q11 = 1.0 * q_val
        else:
            r_val = float(max(measurement_noise, 1e-12))
            q00 = 0.25 * process_noise
            q01 = 0.5 * process_noise
            q11 = 1.0 * process_noise

        if not np.isfinite(pi) or pi <= 0:
            x0 = x0 + x1
            c00 = c00 + 2.0 * c01 + c11 + q00
            c01 = c01 + c11 + q01
            c11 = c11 + q11
            level[i] = x0
            velocity[i] = x1
            continue

        x0 = x0 + x1
        c00_pred = c00 + 2.0 * c01 + c11 + q00
        c01_pred = c01 + c11 + q01
        c11_pred = c11 + q11

        innovation = pi - x0
        S = c00_pred + r_val
        s_val = max(S, 1e-12)

        k0 = c00_pred / s_val
        k1 = c01_pred / s_val

        x0 += k0 * innovation
        x1 += k1 * innovation

        c11 = max(c11_pred - k1 * c01_pred, 1e-14)
        c00 = max((1.0 - k0) * c00_pred, 1e-14)
        c01 = (1.0 - k0) * c01_pred

        level[i] = x0
        velocity[i] = x1
        std[i] = np.sqrt(s_val)

    spread = p - level
    s_spread = pd.Series(spread).rolling(60, min_periods=20).std().to_numpy()
    s_atr = np.where(np.isfinite(a) & (a > 0), a, 1e-4)
    denom = np.where(np.isfinite(s_spread) & (s_spread > 0), np.maximum(s_spread, s_atr), s_atr)
    z = np.where(np.isfinite(spread), spread / np.maximum(denom, 1e-12), 0.0)

    return KalmanResult(level, velocity, std, z)


def yang_zhang_volatility(
    open_,
    high,
    low,
    close,
    window: int = 20,
) -> np.ndarray:
    """Rolling Yang-Zhang volatility in log-return units (not annualized)."""
    o, h, l, c = [np.asarray(v, dtype=float) for v in (open_, high, low, close)]
    if not (len(o) == len(h) == len(l) == len(c)):
        raise ValueError("OHLC arrays must have equal length")
    if window < 2:
        raise ValueError("window must be >= 2")

    if (o <= 0).any() or (h <= 0).any() or (l <= 0).any() or (c <= 0).any():
        raise ValueError("OHLC prices must be strictly positive")
    if not (np.isfinite(o).all() and np.isfinite(h).all() and np.isfinite(l).all() and np.isfinite(c).all()):
        raise ValueError("OHLC prices must be finite")

    if (h < l).any() or (h < o).any() or (h < c).any() or (l > o).any() or (l > c).any():
        raise ValueError("Invalid OHLC bar geometry: high must be >= open, close, low")

    n = len(c)
    out = np.full(n, np.nan)
    if n < window + 1:
        return out

    overnight = np.log(o[1:] / c[:-1])
    intraday = np.log(c / o)
    ho = np.log(h / o)
    lo = np.log(l / o)
    hc = np.log(h / c)
    lc = np.log(l / c)
    rs_all = ho * hc + lo * lc

    k = 0.34 / (1.34 + (window + 1) / (window - 1))

    s_overnight = pd.Series(overnight)
    s_intraday = pd.Series(intraday)
    s_rs = pd.Series(rs_all)

    vo_vec = np.full(n, np.nan)
    vo_vec[1:] = s_overnight.rolling(window, min_periods=window).var(ddof=1).to_numpy()
    vc_vec = s_intraday.rolling(window, min_periods=window).var(ddof=1).to_numpy()
    vr_vec = s_rs.rolling(window, min_periods=window).mean().to_numpy()

    total_var = vo_vec + k * vc_vec + (1.0 - k) * vr_vec
    out = np.sqrt(np.maximum(total_var, 0.0))
    out[:window] = np.nan
    return out


def estimate_ou_half_life(
    spread,
    min_phi: float | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, float | bool]:
    """OLS Delta X_t = alpha + phi * X_{t-1} + epsilon_t; valid half-life bounds read from config."""
    cfg, _ = _resolve_cfg(config)
    mr_cfg = cfg["mean_reversion"]
    eff_min_phi = float(mr_cfg.get("min_phi", -0.02)) if min_phi is None else float(min_phi)
    hl_min = float(mr_cfg["half_life_min"])
    hl_max = float(mr_cfg["half_life_max"])

    x = np.asarray(spread, dtype=float)
    if len(x) < 20 or not np.isfinite(x).all():
        return {"alpha": float("nan"), "phi": float("nan"), "half_life": float("inf"), "valid": False}

    lag = x[:-1]
    delta = np.diff(x)
    var_lag = np.var(lag)
    if not np.isfinite(var_lag) or var_lag <= 1e-14:
        return {"alpha": float("nan"), "phi": float("nan"), "half_life": float("inf"), "valid": False}

    mean_lag = np.mean(lag)
    mean_delta = np.mean(delta)
    sxx = np.dot(lag - mean_lag, lag - mean_lag)
    if sxx <= 1e-14 or not np.isfinite(sxx):
        return {"alpha": float("nan"), "phi": float("nan"), "half_life": float("inf"), "valid": False}
    sxy = np.dot(lag - mean_lag, delta - mean_delta)
    phi = sxy / sxx
    alpha = mean_delta - phi * mean_lag

    if not np.isfinite(phi) or phi >= eff_min_phi or 1.0 + phi <= 0:
        hl = float("inf")
    else:
        theta = -np.log1p(phi)
        hl = float(np.log(2.0) / theta) if theta > 0 else float("inf")

    valid = bool(np.isfinite(hl) and hl_min <= hl <= hl_max)
    return {
        "alpha": float(alpha) if np.isfinite(alpha) else float("nan"),
        "phi": float(phi) if np.isfinite(phi) else float("nan"),
        "half_life": hl,
        "valid": valid,
    }


def dynamic_time_stop(
    half_life: float,
    timeframe: str = "H1",
    *,
    config: dict[str, Any] | None = None,
) -> int:
    """Dynamic bar time-stop strictly validated against supported timeframes.

    Raises ValueError on invalid or unmapped timeframe strings instead of silently
    falling back to H1!
    """
    tf_norm = normalize_timeframe(timeframe=timeframe)
    cfg, _ = _resolve_cfg(config)
    ts_map = cfg["mean_reversion"]["time_stop"]
    if tf_norm not in ts_map:
        raise ValueError(f"No time_stop configuration defined for timeframe '{tf_norm}'")
    spec = ts_map[tf_norm]
    if not np.isfinite(half_life) or half_life <= 0:
        return int(spec["fallback_bars"])
    return int(np.clip(float(spec["multiplier"]) * half_life, int(spec["min_bars"]), int(spec["max_bars"])))


def evaluate_stigma_trigger(
    *,
    regime: str,
    hurst: float,
    half_life: float,
    z_score,
    level,
    velocity,
    innovation_std,
    atr,
    open_,
    close,
    high_=None,
    low_=None,
    ema_200=None,
    variance_ratio: float = float("nan"),
    macro_bias: int = 0,
    cost_price: float = 0.0,
    sigma_yz: float = float("nan"),
    sigma_yz_median: float = float("nan"),
    strategy_mode: str = "BOTH",
    return_reason: bool = False,
    timeframe: str = "H1",
    config: dict[str, Any] | None = None,
) -> dict[str, Any] | tuple[dict[str, Any] | None, str]:
    """Evaluate causal trigger conditions with Net R:R Gate and Cost-to-SL protection."""
    def fail(reason: str):
        return (None, reason) if return_reason else None

    # Strictly validate timeframe immediately (never allow silent invalid fallback!)
    tf_norm = normalize_timeframe(timeframe=timeframe)
    cfg, cfg_hash = _resolve_cfg(config)
    mr_cfg = cfg["mean_reversion"]
    mom_cfg = cfg["momentum"]
    risk_cfg = cfg["risk"]

    min_risk_cost_mult = float(risk_cfg["min_risk_to_cost_multiple"])
    min_net_rr_tp2 = float(risk_cfg["min_net_rr_tp2"])

    # Regime isolation filter
    mode_upper = strategy_mode.upper()
    if mode_upper == "OU_ONLY" and regime != "OU_MEAN_REVERSION":
        return fail("STRATEGY_MODE_VETO")
    elif mode_upper == "MOM_ONLY" and regime != "KALMAN_MOMENTUM":
        return fail("STRATEGY_MODE_VETO")

    arrays = [np.asarray(v, dtype=float) for v in (z_score, level, velocity, innovation_std, atr, open_, close)]
    z, x, v, s, a, o, c = arrays
    n = len(c)

    h = np.asarray(high_, dtype=float) if high_ is not None else None
    l = np.asarray(low_, dtype=float) if low_ is not None else None
    e = np.asarray(ema_200, dtype=float) if ema_200 is not None else None

    if n < 3 or any(len(q) != n for q in arrays):
        return fail("INSUFFICIENT_BARS")
    if not all(np.isfinite(q[-3:]).all() for q in arrays):
        return fail("NON_FINITE_DATA")
    if a[-1] <= 0 or not np.isfinite(hurst) or (o[-1] <= 0) or (c[-1] <= 0):
        return fail("INVALID_PRICES_OR_ATR")
    if macro_bias not in (-1, 0, 1):
        return fail("INVALID_MACRO_BIAS")

    if e is not None and len(e) >= 3 and np.isfinite(e[-1]):
        e_now = float(e[-1])
        e_prev20 = float(e[-20]) if (len(e) >= 20 and np.isfinite(e[-20])) else float(e[0])
    else:
        e_now = float(c[-1])
        e_prev20 = float(c[-1])

    entry = float(c[-1])
    side = None
    stop = tp1 = tp2 = None
    hold = int(mom_cfg["default_hold_bars"])
    risk = float(mom_cfg["stop_atr_multiple"]) * float(a[-1])

    # 1. OU Mean-Reversion Regime
    if regime == "OU_MEAN_REVERSION":
        max_vel_atr = float(mr_cfg["max_velocity_atr"])
        max_ema_slope_atr = float(mr_cfg["max_ema200_slope_20bar_atr"])
        if abs(v[-1]) > max_vel_atr * a[-1] or abs(e_now - e_prev20) > max_ema_slope_atr * a[-1]:
            return fail("TRENDING_SLOPE_VETO")

        hl_min = float(mr_cfg["half_life_min"])
        hl_max = float(mr_cfg["half_life_max"])
        if not (hl_min <= half_life <= hl_max):
            return fail("OU_HALFLIFE_OUT_OF_BOUNDS")

        risk = float(mr_cfg["stop_atr_multiple"]) * float(a[-1])
        if cost_price > 0 and risk < min_risk_cost_mult * cost_price:
            return fail("HIGH_COST_TO_SL")

        hold = dynamic_time_stop(half_life, timeframe=tf_norm, config=cfg)

        q_close = float(mr_cfg["candle_close_quantile"])
        bar_rng = (h[-1] - l[-1]) if (h is not None and l is not None and len(h) == n) else 0.0
        upper_40_long = ((c[-1] - l[-1]) >= q_close * bar_rng) if bar_rng > 1e-12 else True
        lower_40_short = ((h[-1] - c[-1]) >= q_close * bar_rng) if bar_rng > 1e-12 else True

        is_fx = (entry < 200.0 and cost_price < 0.1)
        has_prior_bar = (h is not None and l is not None and len(h) >= 2 and len(l) >= 2)
        prior_mid = (h[-2] + l[-2]) / 2.0 if has_prior_bar else 0.0
        reclaim_long = (c[-1] >= prior_mid) if (is_fx and has_prior_bar) else True
        reclaim_short = (c[-1] <= prior_mid) if (is_fx and has_prior_bar) else True

        z_ext = float(mr_cfg["z_extreme_threshold"])
        z_turn = float(mr_cfg["z_turn_threshold"])
        tp1_mult = float(mr_cfg["tp1_r_multiple"])
        tp2_mult = float(mr_cfg["tp2_r_multiple"])

        if np.min(z[-3:]) <= -z_ext and z[-1] > z[-2] and z[-1] >= -z_turn and c[-1] > o[-1] and upper_40_long and reclaim_long:
            if macro_bias < 0:
                return fail("MACRO_VETO_LONG")
            side = "LONG"
            stop = entry - risk
            eff_entry = entry + 0.5 * cost_price
            tp1 = entry + tp1_mult * risk
            tp2 = entry + tp2_mult * risk

            rr_tp2 = (tp2 - eff_entry) / risk
            if rr_tp2 < min_net_rr_tp2:
                return fail("LOW_RR")

        elif np.max(z[-3:]) >= z_ext and z[-1] < z[-2] and z[-1] <= z_turn and c[-1] < o[-1] and lower_40_short and reclaim_short:
            if macro_bias > 0:
                return fail("MACRO_VETO_SHORT")
            side = "SHORT"
            stop = entry + risk
            eff_entry = entry - 0.5 * cost_price
            tp1 = entry - tp1_mult * risk
            tp2 = entry - tp2_mult * risk

            rr_tp2 = (eff_entry - tp2) / risk
            if rr_tp2 < min_net_rr_tp2:
                return fail("LOW_RR")

    # 2. Kalman Momentum Regime
    elif regime == "KALMAN_MOMENTUM":
        risk = float(mom_cfg["stop_atr_multiple"]) * float(a[-1])
        if cost_price > 0 and risk < min_risk_cost_mult * cost_price:
            return fail("HIGH_COST_TO_SL")

        if np.isfinite(sigma_yz) and np.isfinite(sigma_yz_median) and sigma_yz <= sigma_yz_median:
            return fail("YZ_VOL_NOT_EXPANDING")

        min_vel_atr = float(mom_cfg["min_velocity_atr"])
        if abs(v[-1]) <= min_vel_atr * a[-1]:
            return fail("INSUFFICIENT_VELOCITY")

        if e is not None and len(e) >= 3 and np.isfinite(e[-1]):
            htf_bullish = (c[-1] > e_now and (e_now > e_prev20 or x[-1] > e_now))
            htf_bearish = (c[-1] < e_now and (e_now < e_prev20 or x[-1] < e_now))
        else:
            htf_bullish = True
            htf_bearish = True

        tp1_mult = float(mom_cfg["tp1_r_multiple"])
        tp2_mult = float(mom_cfg["tp2_r_multiple"])

        pullback_long = (-1.0 <= z[-1] <= 0.25) or (-1.0 <= np.min(z[-3:]) <= 0.2 and z[-1] <= 0.8)
        trend_long = (x[-1] > x[-10]) if n >= 10 else (x[-1] > x[0])
        breakout_long = (c[-1] > o[-1]) and (c[-1] > h[-2] if (h is not None and len(h) >= 2) else True)

        if v[-1] > 0 and trend_long and pullback_long and breakout_long:
            if not htf_bullish:
                return fail("HTF_TREND_MISALIGNED")
            if macro_bias < 0:
                return fail("MACRO_VETO_LONG")
            side = "LONG"
            stop = entry - risk
            eff_entry = entry + 0.5 * cost_price
            tp1 = entry + tp1_mult * risk
            tp2 = entry + tp2_mult * risk

            rr_tp2 = (tp2 - eff_entry) / risk
            if rr_tp2 < min_net_rr_tp2:
                return fail("LOW_RR")

        pullback_short = (-0.25 <= z[-1] <= 1.0) or (-0.2 <= np.max(z[-3:]) <= 1.0 and z[-1] >= -0.8)
        trend_short = (x[-1] < x[-10]) if n >= 10 else (x[-1] < x[0])
        breakdown_short = (c[-1] < o[-1]) and (c[-1] < l[-2] if (l is not None and len(l) >= 2) else True)

        if v[-1] < 0 and trend_short and pullback_short and breakdown_short:
            if not htf_bearish:
                return fail("HTF_TREND_MISALIGNED")
            if macro_bias > 0:
                return fail("MACRO_VETO_SHORT")
            side = "SHORT"
            stop = entry + risk
            eff_entry = entry - 0.5 * cost_price
            tp1 = entry - tp1_mult * risk
            tp2 = entry - tp2_mult * risk

            rr_tp2 = (eff_entry - tp2) / risk
            if rr_tp2 < min_net_rr_tp2:
                return fail("LOW_RR")

    if side is None or stop is None or tp1 is None or tp2 is None:
        return fail("SETUP_NOT_TRIGGERED")

    eff_entry = entry + (0.5 * cost_price if side == "LONG" else -0.5 * cost_price)
    rr1 = abs(tp1 - eff_entry) / risk
    rr2 = abs(tp2 - eff_entry) / risk

    sig_data = {
        "side": side,
        "entry": entry,
        "stop_loss": float(stop),
        "tp1": float(tp1),
        "tp2": float(tp2),
        "max_hold_bars": hold,
        "timeframe": tf_norm,
        "regime": regime,
        "hurst": float(hurst),
        "variance_ratio": float(variance_ratio),
        "half_life": float(half_life),
        "risk": float(risk),
        "rr_tp1": float(rr1),
        "rr_tp2": float(rr2),
        "tp_mode": "scale_out_runner" if regime == "KALMAN_MOMENTUM" else "scale_out",
        "config_hash": cfg_hash,
    }
    return (sig_data, "SUCCESS") if return_reason else sig_data
