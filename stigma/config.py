"""Single source of truth for Stigma research & econometrics configuration.

Loads and validates `configs/research.json`, computes a deterministic SHA-256
`config_hash` over canonical JSON, and eliminates config/code drift across
`quant_engine`, `decision`, `backtest_engine`, `run_pipeline`, and `run_matrix`.

IMPORTANT: Phase 1 preserves exact existing thresholds without parameter optimization.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "configs" / "research.json"

DEFAULT_RESEARCH_CONFIG: dict[str, Any] = {
    "schema_version": "1.1.0",
    "model_version": "stigma-phase1-v1",
    "status": "RESEARCH_ONLY",
    "live_execution_enabled": False,
    "decision_window": {
        "window_bars": 350,
        "min_bars": 150,
        "ou_regression_bars": 120,
    },
    "hurst_window": 100,
    "hurst_lags": [2, 4, 8, 16],
    "vr_lag": 2,
    "multi_lag_vr": False,
    "random_walk_veto": {
        "hurst_min": 0.47,
        "hurst_max": 0.53,
        "vr_min": 0.95,
        "vr_max": 1.05,
    },
    "mean_reversion": {
        "hurst_strict_max": 0.47,
        "hurst_combo_max": 0.50,
        "variance_ratio_combo_max": 0.90,
        "min_phi": -0.02,
        "half_life_min": 2.0,
        "half_life_max": 40.0,
        "max_velocity_atr": 0.12,
        "max_ema200_slope_20bar_atr": 2.5,
        "z_extreme_threshold": 2.20,
        "z_turn_threshold": 2.05,
        "candle_close_quantile": 0.60,
        "stop_atr_multiple": 1.4,
        "tp1_r_multiple": 1.15,
        "tp2_r_multiple": 2.0,
        "time_stop": {
            "H1": {"multiplier": 2.0, "min_bars": 6, "max_bars": 24, "fallback_bars": 6},
            "M15": {"multiplier": 3.0, "min_bars": 16, "max_bars": 48, "fallback_bars": 16},
            "M5": {"multiplier": 3.0, "min_bars": 16, "max_bars": 48, "fallback_bars": 16},
        },
    },
    "momentum": {
        "hurst_strict_min": 0.53,
        "hurst_combo_min": 0.50,
        "variance_ratio_combo_min": 1.10,
        "min_velocity_atr": 0.05,
        "stop_atr_multiple": 1.6,
        "tp1_r_multiple": 1.0,
        "tp2_r_multiple": 2.5,
        "default_hold_bars": 24,
        "trail_atr_multiple": 1.2,
    },
    "risk": {
        "min_risk_to_cost_multiple": 3.5,
        "min_net_rr_tp2": 1.6,
        "max_concurrent_positions": 1,
        "sl_cooldown_bars": 4,
        "max_same_currency_exposure": 2,
        "extend_hold_floating_r": 0.50,
        "extend_hold_multiplier": 2,
        "enforce_currency_exposure_limit": True,
    },
    "walk_forward": {
        "train_ratio": 0.60,
        "val_ratio": 0.20,
        "oos_ratio": 0.20,
        "min_train_trades": {"M15": 15, "H1": 10, "M5": 15},
        "min_val_trades": {"M15": 6, "H1": 4, "M5": 6},
        "min_train_profit_factor": 1.05,
        "min_val_profit_factor": 1.05,
        "max_val_drawdown_pct": 0.20,
        "min_oos_audit_trades": {"M15": 10, "H1": 6, "M5": 10},
        "min_oos_audit_profit_factor": 1.15,
        "max_oos_audit_drawdown_pct": 0.20,
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(merged.get(k), dict):
            merged[k] = _deep_merge(merged[k], v)
        else:
            merged[k] = copy.deepcopy(v)
    return merged


def canonical_config_json(cfg: dict[str, Any]) -> str:
    """Serialize config deterministically so identical configs produce identical hashes."""
    return json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def compute_config_hash(cfg: dict[str, Any], *, short: bool = False) -> str:
    """Compute SHA-256 hash over canonical config dictionary."""
    digest = hashlib.sha256(canonical_config_json(cfg).encode("utf-8")).hexdigest()
    return digest[:12] if short else digest


@dataclass(frozen=True)
class LoadedResearchConfig:
    data: dict[str, Any]
    config_hash: str
    short_hash: str
    source_path: str


_CACHED_DEFAULT: LoadedResearchConfig | None = None
_CACHED_MTIME_NS: int | None = None
_CACHED_ENV_SIG: tuple | None = None


def validate_research_config(cfg: dict[str, Any]) -> None:
    """Validate structural and mathematical sanity of research config."""
    if cfg.get("live_execution_enabled") is not False:
        raise ValueError("Phase 1 safety violation: live_execution_enabled must be False")
    hw = int(cfg["hurst_window"])
    if hw < 32:
        raise ValueError(f"hurst_window must be >= 32, got {hw}")
    lags = cfg.get("hurst_lags", [])
    if not isinstance(lags, (list, tuple)) or len(lags) < 2:
        raise ValueError("hurst_lags must contain at least 2 lags")

    rw = cfg["random_walk_veto"]
    if not isinstance(rw, dict) or not (0.0 < float(rw["hurst_min"]) <= float(rw["hurst_max"]) < 1.0):
        raise ValueError(f"Invalid random_walk_veto hurst bounds: {rw}")
    if not (0.0 < float(rw["vr_min"]) <= float(rw["vr_max"])):
        raise ValueError(f"Invalid random_walk_veto vr bounds: {rw}")

    mr = cfg["mean_reversion"]
    if not (0.0 < float(mr["half_life_min"]) < float(mr["half_life_max"])):
        raise ValueError("mean_reversion half_life_min must be < half_life_max")
    for tf_req in ("M15", "H1"):
        if tf_req not in mr.get("time_stop", {}):
            raise ValueError(f"mean_reversion.time_stop missing required timeframe '{tf_req}'")

    wf = cfg["walk_forward"]
    if int(cfg["risk"].get("max_concurrent_positions", 1)) != 1:
        raise ValueError("max_concurrent_positions must be 1: engine is strictly single-position per strategy")
    if int(cfg["risk"]["sl_cooldown_bars"]) < 0 or int(cfg["risk"]["max_same_currency_exposure"]) < 0:
        raise ValueError("risk cooldown/exposure limits must be >= 0")
    ratio_sum = float(wf["train_ratio"]) + float(wf["val_ratio"]) + float(wf["oos_ratio"])
    if abs(ratio_sum - 1.0) > 1e-6:
        raise ValueError(f"walk_forward split ratios must sum to 1.0, got {ratio_sum}")


ENV_RISK_OVERRIDES = {
    "SL_COOLDOWN_BARS": ("sl_cooldown_bars", int),
    "MAX_SAME_CURRENCY_EXPOSURE": ("max_same_currency_exposure", int),
    "ENFORCE_CURRENCY_EXPOSURE_LIMIT": (
        "enforce_currency_exposure_limit",
        lambda s: str(s).strip().lower() in ("1", "true", "yes", "on"),
    ),
}


def _env_signature() -> tuple:
    return tuple(os.environ.get(k) for k in ENV_RISK_OVERRIDES)


def _env_risk_overrides() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for env_key, (cfg_key, caster) in ENV_RISK_OVERRIDES.items():
        raw = os.environ.get(env_key)
        if raw is not None and str(raw).strip() != "":
            out[cfg_key] = caster(raw)
    return out


def load_research_config(
    path: str | Path | None = None,
    *,
    overrides: dict[str, Any] | None = None,
    use_cache: bool = True,
    apply_env_overrides: bool = True,
) -> LoadedResearchConfig:
    """Load, validate, and hash research configuration from JSON."""
    global _CACHED_DEFAULT, _CACHED_MTIME_NS, _CACHED_ENV_SIG

    target = Path(path) if path is not None else DEFAULT_CONFIG_PATH
    is_default = (path is None and not overrides and apply_env_overrides)

    if is_default and use_cache and _CACHED_DEFAULT is not None and _CACHED_ENV_SIG == _env_signature():
        try:
            mtime_ns = target.stat().st_mtime_ns if target.exists() else None
        except OSError:
            mtime_ns = None
        if mtime_ns == _CACHED_MTIME_NS:
            return _CACHED_DEFAULT

    raw: dict[str, Any] = {}
    if target.exists():
        loaded = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(loaded, dict):
            raise ValueError(f"Research config at {target} must be a JSON object")
        # Legacy migration: if random_walk_veto was a 2-element list [0.46, 0.54], fail loudly
        # if drift exists against canonical schema unless structured dict is provided.
        if isinstance(loaded.get("random_walk_veto"), list):
            raise ValueError(
                f"Legacy drifted config format in {target}: 'random_walk_veto' is a list {loaded['random_walk_veto']}; "
                "must be an explicit dict with hurst_min, hurst_max, vr_min, vr_max."
            )
        raw = loaded
    elif path is not None:
        raise FileNotFoundError(f"Explicitly requested config file not found: {target}")

    merged = _deep_merge(DEFAULT_RESEARCH_CONFIG, raw)
    if overrides:
        merged = _deep_merge(merged, overrides)
    if apply_env_overrides:
        env_risk = _env_risk_overrides()
        if env_risk:
            merged = _deep_merge(merged, {"risk": env_risk})

    validate_research_config(merged)
    full_hash = compute_config_hash(merged, short=False)
    short_hash = full_hash[:12]
    result = LoadedResearchConfig(
        data=merged,
        config_hash=full_hash,
        short_hash=short_hash,
        source_path=str(target) if target.exists() else "DEFAULT_IN_MEMORY",
    )
    if is_default:
        try:
            _CACHED_MTIME_NS = target.stat().st_mtime_ns if target.exists() else None
        except OSError:
            _CACHED_MTIME_NS = None
        _CACHED_DEFAULT = result
        _CACHED_ENV_SIG = _env_signature()
    return result
