"""Unique Strategy Identity & Legacy Key Quarantine for Stigma Quant Engine.

Resolves Phase 1 Defect A:
Previously, trackers, cursors, SL cooldowns, and signal deduplicators keyed solely by
`SYMBOL:STRATEGY_MODE` (e.g. `NAS100:OU_ONLY`), causing collisions across:
  - Different timeframes (`M15` vs `H1`)
  - Different macro modes (`Autonomous` vs `EMA200_Direction` vs `External_Begonya_Macro`)
  - Different data sources (`MT5` vs `BINANCE`)
  - Different config / model versions (`config_hash` / `model_version`)

Canonical Strategy Identity Format (6 colon-separated fields):
    `{SOURCE}:{SYMBOL}:{TIMEFRAME}:{STRATEGY_MODE}:{MACRO_MODE}:{VERSION_TAG}`
where `VERSION_TAG` is `{MODEL_VERSION}@{SHORT_CONFIG_HASH}` (12-char sha256 prefix).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from stigma.config import load_research_config

VALID_TIMEFRAMES = {"M5": 5, "M15": 15, "H1": 60}
MINUTES_TO_TIMEFRAME = {5: "M5", 15: "M15", 60: "H1"}

CANONICAL_MACRO_MODES = {
    "AUTONOMOUS": "Autonomous",
    "NONE": "Autonomous",
    "NEUTRAL": "Autonomous",
    "0": "Autonomous",
    "EMA200_DIRECTION": "EMA200_Direction",
    "EMA200": "EMA200_Direction",
    "DYNAMIC": "EMA200_Direction",
    "EXTERNAL_BEGONYA_MACRO": "External_Begonya_Macro",
    "EXTERNAL_MACRO": "External_Begonya_Macro",
    # Legacy alias explicitly marked; callers must specify whether they mean EMA200 or External.
    # For strategy identity stability when reading legacy whitelist definitions that used
    # `"mode": "Begonya_Macro"`, normalize_macro_mode maps it explicitly depending on `legacy_begonya_policy`.
}


def normalize_timeframe(timeframe: str | None = None, timeframe_minutes: int | None = None) -> str:
    """Strictly resolve and validate timeframe string (`M5`, `M15`, `H1`). Never silently default to H1 on mismatch."""
    tf_str: str | None = None
    if timeframe is not None and str(timeframe).strip():
        cand = str(timeframe).strip().upper()
        if cand not in VALID_TIMEFRAMES:
            raise ValueError(f"Unsupported timeframe '{timeframe}'. Valid timeframes: {sorted(VALID_TIMEFRAMES)}")
        tf_str = cand

    tf_from_min: str | None = None
    if timeframe_minutes is not None:
        m = int(timeframe_minutes)
        if m not in MINUTES_TO_TIMEFRAME:
            raise ValueError(
                f"Unsupported timeframe_minutes '{timeframe_minutes}'. Valid values: {sorted(MINUTES_TO_TIMEFRAME)}"
            )
        tf_from_min = MINUTES_TO_TIMEFRAME[m]

    if tf_str is not None and tf_from_min is not None and tf_str != tf_from_min:
        raise ValueError(
            f"Timeframe mismatch: timeframe='{tf_str}' ({VALID_TIMEFRAMES[tf_str]}m) "
            f"contradicts timeframe_minutes={timeframe_minutes} ({tf_from_min})"
        )

    resolved = tf_str or tf_from_min
    if resolved is None:
        raise ValueError("Explicit timeframe or timeframe_minutes is required; refusing silent fallback")
    return resolved


def timeframe_to_minutes(timeframe: str) -> int:
    tf = normalize_timeframe(timeframe=timeframe)
    return VALID_TIMEFRAMES[tf]


def normalize_macro_mode(
    raw_mode: str | None,
    *,
    legacy_begonya_target: str = "External_Begonya_Macro",
) -> str:
    """Normalize macro mode label, separating internal EMA200 direction from true external macro."""
    if raw_mode is None or not str(raw_mode).strip():
        return "Autonomous"
    cleaned = str(raw_mode).strip()
    upper = cleaned.upper()
    if upper in CANONICAL_MACRO_MODES:
        return CANONICAL_MACRO_MODES[upper]
    if upper == "BEGONYA_MACRO":
        # Legacy label was overloaded in pre-Phase-1 code:
        # In backtests/scanner it ran EMA200 (`macro_bias='dynamic'`), while claiming Begonya Macro.
        if legacy_begonya_target not in ("EMA200_Direction", "External_Begonya_Macro"):
            raise ValueError(f"Invalid legacy_begonya_target: {legacy_begonya_target}")
        return legacy_begonya_target
    raise ValueError(
        f"Unknown macro_mode '{raw_mode}'. Allowed: Autonomous, EMA200_Direction, External_Begonya_Macro"
    )


@dataclass(frozen=True)
class StrategyIdentity:
    source: str
    symbol: str
    timeframe: str
    strategy_mode: str
    macro_mode: str
    model_version: str
    config_hash: str

    @property
    def short_config_hash(self) -> str:
        return self.config_hash[:12]

    @property
    def version_tag(self) -> str:
        return f"{self.model_version}@{self.short_config_hash}"

    @property
    def strategy_id(self) -> str:
        return (
            f"{self.source}:{self.symbol}:{self.timeframe}:"
            f"{self.strategy_mode}:{self.macro_mode}:{self.version_tag}"
        )

    def to_dict(self) -> dict[str, str]:
        return {
            "strategy_id": self.strategy_id,
            "source": self.source,
            "symbol": self.symbol,
            "timeframe": self.timeframe,
            "strategy_mode": self.strategy_mode,
            "macro_mode": self.macro_mode,
            "model_version": self.model_version,
            "config_hash": self.config_hash,
        }


def build_strategy_identity(
    *,
    symbol: str,
    timeframe: str,
    strategy_mode: str,
    macro_mode: str = "Autonomous",
    source: str = "LOCAL",
    model_version: str | None = None,
    config_hash: str | None = None,
    legacy_begonya_target: str = "External_Begonya_Macro",
) -> StrategyIdentity:
    """Build a canonical, collision-free StrategyIdentity."""
    if not symbol or not str(symbol).strip():
        raise ValueError("StrategyIdentity requires non-empty symbol")
    if not strategy_mode or not str(strategy_mode).strip():
        raise ValueError("StrategyIdentity requires non-empty strategy_mode")

    tf_norm = normalize_timeframe(timeframe=timeframe)
    src_norm = str(source or "LOCAL").strip().upper()
    sym_norm = str(symbol).strip().upper()
    strat_norm = str(strategy_mode).strip().upper()
    if strat_norm not in ("OU_ONLY", "MOM_ONLY", "BOTH", "OU_MEAN_REVERSION", "KALMAN_MOMENTUM"):
        raise ValueError(f"Unsupported strategy_mode '{strategy_mode}'")

    macro_norm = normalize_macro_mode(macro_mode, legacy_begonya_target=legacy_begonya_target)

    if model_version is None or config_hash is None:
        cfg = load_research_config()
        if model_version is None:
            model_version = str(cfg.data.get("model_version", "stigma-phase1-v1"))
        if config_hash is None:
            config_hash = cfg.config_hash

    mv_clean = str(model_version).strip().replace(":", "_")
    ch_clean = str(config_hash).strip().lower()
    if len(ch_clean) < 8:
        raise ValueError(f"config_hash must be at least 8 hex characters, got '{config_hash}'")

    return StrategyIdentity(
        source=src_norm,
        symbol=sym_norm,
        timeframe=tf_norm,
        strategy_mode=strat_norm,
        macro_mode=macro_norm,
        model_version=mv_clean,
        config_hash=ch_clean,
    )


def strategy_identity_from_mapping(
    spec: dict[str, Any],
    *,
    default_source: str = "LOCAL",
    default_timeframe: str | None = None,
    default_macro_mode: str = "Autonomous",
    model_version: str | None = None,
    config_hash: str | None = None,
    legacy_begonya_target: str = "External_Begonya_Macro",
) -> StrategyIdentity:
    """Extract or construct a StrategyIdentity from a strategy spec, signal, or position dict."""
    raw_tf = spec.get("timeframe") or spec.get("tf") or default_timeframe
    if raw_tf is None:
        raise ValueError(f"Missing explicit timeframe in strategy/signal mapping for symbol={spec.get('symbol')}")
    raw_macro = spec.get("macro_mode") if spec.get("macro_mode") is not None else spec.get("mode", default_macro_mode)
    raw_source = spec.get("source") or default_source
    raw_mv = spec.get("model_version") or model_version
    raw_ch = spec.get("config_hash") or config_hash
    return build_strategy_identity(
        symbol=str(spec["symbol"]),
        timeframe=str(raw_tf),
        strategy_mode=str(spec.get("strategy_mode") or spec.get("regime") or ""),
        macro_mode=str(raw_macro),
        source=str(raw_source),
        model_version=raw_mv,
        config_hash=raw_ch,
        legacy_begonya_target=legacy_begonya_target,
    )


def is_canonical_strategy_id(key: str) -> bool:
    """Return True if key conforms to the 6-part canonical StrategyIdentity format."""
    if not isinstance(key, str):
        return False
    parts = key.split(":")
    if len(parts) != 6:
        return False
    src, sym, tf, strat, macro, ver = parts
    if not (src and sym and ver and "@" in ver):
        return False
    if tf not in VALID_TIMEFRAMES:
        return False
    if strat not in ("OU_ONLY", "MOM_ONLY", "BOTH", "OU_MEAN_REVERSION", "KALMAN_MOMENTUM"):
        return False
    if macro not in ("Autonomous", "EMA200_Direction", "External_Begonya_Macro"):
        return False
    return True
