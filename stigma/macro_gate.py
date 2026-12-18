"""Causal macro-bias adapter and historical snapshot timeline resolver.

Resolves Phase 1 Defect C (Macro Causality):
1. Strictly separates:
   - `Autonomous`: neutral (`macro_bias = 0`), no external data, no EMA200 macro filter.
   - `EMA200_Direction`: internal price-derived directional trend filter (`+1` if `Close > EMA200` else `-1`).
     Explicitly labeled as `INTERNAL_EMA200_DIRECTION` (NEVER presented as external Begonya macro data).
   - `External_Begonya_Macro`: true external Begonya macro snapshot data (`macro_bias_gate.json` /
     `macro_gate_history.jsonl`) evaluated under strict temporal causality:
         `macro_timestamp <= decision_timestamp`
     Future snapshots (`macro_timestamp > decision_timestamp`) are NEVER assigned to past decisions.
     When no causal external snapshot exists at or before `decision_timestamp`, returns
     `macro_bias = 0` with explicit status `NO_DATA` or `UNKNOWN` and `causal_valid = False` / `available = False`.
2. Never modifies or writes to external project directories.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

SYMBOL_TO_MACRO_ALIAS = {
    "BTCUSDT": "BTC",
    "BTCUSD": "BTC",
    "ETHUSDT": "ETH",
    "SOLUSDT": "SOL",
    "SUIUSDT": "SUI",
    "AVAXUSDT": "AVAX",
    "XRPUSDT": "XRP",
    "ADAUSDT": "ADA",
    "LINKUSDT": "LINK",
    "DOGEUSDT": "DOGE",
    "BNBUSDT": "BNB",
    "NAS100": "SPX",
    "US100": "SPX",
    "SP500": "SPX",
    "US500": "SPX",
    "US30": "SPX",
}


BEGONYA_NAIVE_TZ = "Europe/Istanbul"  # verified: Begonya writes local (UTC+3) naive timestamps


def is_begonya_payload(payload: Any, source_path: Any = None) -> bool:
    """True only for payloads with Begonya macro-gate structure or an explicit Begonya source path."""
    if not isinstance(payload, dict):
        return False
    if str(payload.get("source", "")).strip().lower() == "begonya":
        return True
    has_gates = bool(payload.get("execution_bias_gates") or payload.get("deterministic_execution_bias_gates"))
    if has_gates and "primary_regime" in payload:
        return True
    if source_path and "begonya" in str(source_path).lower() and "macro_bias_gate" in str(source_path).lower():
        return True
    return False


def parse_utc_timestamp(value: Any, *, naive_tz: str | None = None) -> float | None:
    """Parse timestamp into UTC epoch seconds. Returns None on missing/invalid.

    Timezone-naive values are REJECTED (None) unless `naive_tz` (IANA name, e.g. 'UTC' or
    'Europe/Istanbul') explicitly declares the source timezone. Never silently assumes UTC.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            if naive_tz is None:
                return None
            dt = dt.replace(tzinfo=ZoneInfo(naive_tz))
        return dt.astimezone(timezone.utc).timestamp()
    except Exception:
        return None


def format_utc_iso(epoch_sec: float | None) -> str | None:
    if epoch_sec is None:
        return None
    return datetime.fromtimestamp(epoch_sec, tz=timezone.utc).isoformat()


@dataclass(frozen=True)
class MacroResolution:
    macro_mode: str
    macro_source_type: str  # NONE | INTERNAL_EMA200 | EXTERNAL_SNAPSHOT | NO_DATA | UNKNOWN
    status: str  # NEUTRAL_AUTONOMOUS | INTERNAL_EMA200_ACTIVE | CAUSAL_EXTERNAL_OK | NO_DATA | UNKNOWN
    bias: int  # -1, 0, +1
    gate_direction: str  # LONG_ONLY | SHORT_ONLY | NEUTRAL_RANGE | INTERNAL_BULLISH | INTERNAL_BEARISH | NO_DATA | UNKNOWN
    decision_timestamp: str | None
    macro_timestamp: str | None
    causal_check_passed: bool
    primary_regime: str
    volatility_risk_score: float | None
    capital_preservation_mode: bool
    gate_conviction: float | None
    gate_reason: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "macro_mode": self.macro_mode,
            "macro_source_type": self.macro_source_type,
            "status": self.status,
            "bias": self.bias,
            "gate_direction": self.gate_direction,
            "decision_timestamp": self.decision_timestamp,
            "macro_timestamp": self.macro_timestamp,
            "causal_check_passed": self.causal_check_passed,
            "primary_regime": self.primary_regime,
            "volatility_risk_score": self.volatility_risk_score,
            "capital_preservation_mode": self.capital_preservation_mode,
            "gate_conviction": self.gate_conviction,
            "gate_reason": self.gate_reason,
        }


def gate_direction_to_bias(gate_direction: str) -> int:
    gd = str(gate_direction or "").strip().upper()
    if gd in ("LONG_ONLY", "BULLISH", "+1", "1"):
        return 1
    if gd in ("SHORT_ONLY", "BEARISH", "-1"):
        return -1
    return 0


def extract_snapshot_timestamp(
    payload: dict[str, Any],
    wrapper: dict[str, Any] | None = None,
    source_path: Any = None,
) -> tuple[float | None, str | None]:
    """Extract canonical macro timestamp from snapshot payload or JSONL wrapper. Never defaults to 0.0!"""
    candidates = []
    if isinstance(wrapper, dict):
        # Prefer recorded_at (UTC-aware archival instant) or generated_at if valid;
        # note: Begonya payload 'timestamp' may lack tzinfo unless generated in UTC.
        if wrapper.get("macro_timestamp"):
            candidates.append(wrapper.get("macro_timestamp"))
        if wrapper.get("recorded_at"):
            candidates.append(wrapper.get("recorded_at"))
        if wrapper.get("generated_at"):
            candidates.append(wrapper.get("generated_at"))
    if isinstance(payload, dict):
        for k in ("macro_timestamp", "timestamp_utc", "generated_at_utc", "timestamp", "generated_at"):
            if payload.get(k):
                candidates.append(payload.get(k))

    naive_tz = BEGONYA_NAIVE_TZ if (is_begonya_payload(payload, source_path)
                                    or (isinstance(wrapper, dict) and is_begonya_payload(payload, wrapper.get("source_path")))) else None
    for raw in candidates:
        ts = parse_utc_timestamp(raw, naive_tz=naive_tz)
        if ts is not None:
            return ts, format_utc_iso(ts)
    return None, None


class CausalMacroTimeline:
    """Chronological timeline of external macro snapshots enforcing `macro_timestamp <= decision_timestamp`."""

    def __init__(self, snapshots: list[tuple[float, str, dict[str, Any]]] | None = None) -> None:
        cleaned = list(snapshots or [])
        cleaned.sort(key=lambda item: item[0])
        self._snapshots: list[tuple[float, str, dict[str, Any]]] = cleaned

    def __len__(self) -> int:
        return len(self._snapshots)

    @classmethod
    def from_jsonl(cls, history_path: str | Path | None) -> "CausalMacroTimeline":
        if history_path is None:
            return cls([])
        p = Path(history_path)
        if not p.exists() or not p.is_file():
            return cls([])
        entries: list[tuple[float, str, dict[str, Any]]] = []
        try:
            with p.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if not line.strip():
                        continue
                    try:
                        wrapper = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(wrapper, dict):
                        continue
                    payload = wrapper.get("payload") if isinstance(wrapper.get("payload"), dict) else wrapper
                    ts, ts_iso = extract_snapshot_timestamp(payload, wrapper=wrapper)
                    # CRITICAL CAUSALITY RULE: snapshots without a valid parseable timestamp are rejected
                    # (never assigned ts=0.0 which would poison all historical bars!).
                    if ts is not None and ts_iso is not None:
                        entries.append((ts, ts_iso, payload))
        except OSError as exc:
            logger.warning("Could not read macro timeline '%s': %s", p, exc)
        return cls(entries)

    @classmethod
    def from_single_file(cls, snapshot_path: str | Path | None) -> "CausalMacroTimeline":
        if snapshot_path is None:
            return cls([])
        p = Path(snapshot_path)
        if not p.exists() or not p.is_file():
            return cls([])
        try:
            payload = json.loads(p.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                return cls([])
            ts, ts_iso = extract_snapshot_timestamp(payload, source_path=str(p))
            if ts is None or ts_iso is None:
                return cls([])
            return cls([(ts, ts_iso, payload)])
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not parse macro snapshot '%s': %s", p, exc)
            return cls([])

    def resolve(
        self,
        *,
        symbol: str,
        decision_time: Any,
        max_staleness_seconds: float | None = None,
    ) -> MacroResolution:
        """Resolve external macro snapshot strictly at or before `decision_time`."""
        # Decision (bar) times are the pipeline's UTC clock: naive bar times are declared UTC here.
        dec_ts = parse_utc_timestamp(decision_time, naive_tz="UTC")
        dec_iso = format_utc_iso(dec_ts) if dec_ts is not None else (str(decision_time) if decision_time else None)

        if dec_ts is None:
            return MacroResolution(
                macro_mode="External_Begonya_Macro",
                macro_source_type="UNKNOWN",
                status="UNKNOWN",
                bias=0,
                gate_direction="UNKNOWN",
                decision_timestamp=dec_iso,
                macro_timestamp=None,
                causal_check_passed=False,
                primary_regime="UNKNOWN",
                volatility_risk_score=None,
                capital_preservation_mode=False,
                gate_conviction=None,
                gate_reason="INVALID_OR_MISSING_DECISION_TIMESTAMP",
            )

        if not self._snapshots:
            return MacroResolution(
                macro_mode="External_Begonya_Macro",
                macro_source_type="NO_DATA",
                status="NO_DATA",
                bias=0,
                gate_direction="NO_DATA",
                decision_timestamp=dec_iso,
                macro_timestamp=None,
                causal_check_passed=False,
                primary_regime="NO_DATA",
                volatility_risk_score=None,
                capital_preservation_mode=False,
                gate_conviction=None,
                gate_reason="NO_EXTERNAL_MACRO_SNAPSHOTS_AVAILABLE",
            )

        # Find latest snapshot with ts <= dec_ts
        chosen: tuple[float, str, dict[str, Any]] | None = None
        for snap_ts, snap_iso, snap_payload in self._snapshots:
            if snap_ts <= dec_ts:
                chosen = (snap_ts, snap_iso, snap_payload)
            else:
                break

        if chosen is None:
            # All snapshots in timeline are strictly in the FUTURE relative to decision_time!
            earliest_future_iso = self._snapshots[0][1]
            return MacroResolution(
                macro_mode="External_Begonya_Macro",
                macro_source_type="NO_DATA",
                status="NO_DATA",
                bias=0,
                gate_direction="NO_DATA",
                decision_timestamp=dec_iso,
                macro_timestamp=None,
                causal_check_passed=False,
                primary_regime="NO_DATA",
                volatility_risk_score=None,
                capital_preservation_mode=False,
                gate_conviction=None,
                gate_reason=f"NO_CAUSAL_SNAPSHOT_AT_OR_BEFORE_DECISION(earliest={earliest_future_iso})",
            )

        snap_ts, snap_iso, payload = chosen
        if max_staleness_seconds is not None and (dec_ts - snap_ts) > max_staleness_seconds:
            return MacroResolution(
                macro_mode="External_Begonya_Macro",
                macro_source_type="NO_DATA",
                status="NO_DATA",
                bias=0,
                gate_direction="NO_DATA",
                decision_timestamp=dec_iso,
                macro_timestamp=snap_iso,
                causal_check_passed=False,
                primary_regime="NO_DATA",
                volatility_risk_score=None,
                capital_preservation_mode=False,
                gate_conviction=None,
                gate_reason=f"STALE_MACRO_SNAPSHOT(age_sec={int(dec_ts - snap_ts)})",
            )

        # Direct macro_bias scalar file support (e.g. {"macro_bias": 1, "timestamp": ...})
        sym_upper = str(symbol or "").strip().upper()
        alias = SYMBOL_TO_MACRO_ALIAS.get(sym_upper, sym_upper)

        exec_gates = (
            payload.get("execution_bias_gates")
            or payload.get("deterministic_execution_bias_gates")
            or {}
        )
        conv_mults = payload.get("gate_conviction_multipliers") or {}
        gate_reasons = payload.get("deterministic_gate_reasons") or {}

        raw_gate = exec_gates.get(sym_upper) or exec_gates.get(alias)
        if raw_gate is not None:
            gate_dir = str(raw_gate).strip().upper()
            bias = gate_direction_to_bias(gate_dir)
            status = "CAUSAL_EXTERNAL_OK"
            reason = gate_reasons.get(sym_upper) or gate_reasons.get(alias) or "EXTERNAL_EXECUTION_BIAS_GATE"
        elif "macro_bias" in payload:
            try:
                raw_b = int(payload["macro_bias"])
            except (TypeError, ValueError):
                raw_b = 0
            if raw_b in (-1, 0, 1):
                bias = raw_b
                gate_dir = "LONG_ONLY" if bias == 1 else ("SHORT_ONLY" if bias == -1 else "NEUTRAL_RANGE")
                status = "CAUSAL_EXTERNAL_OK"
                reason = "EXTERNAL_SCALAR_MACRO_BIAS"
            else:
                bias = 0
                gate_dir = "UNKNOWN"
                status = "UNKNOWN"
                reason = f"INVALID_MACRO_BIAS_VALUE({payload.get('macro_bias')})"
        else:
            bias = 0
            gate_dir = "UNKNOWN"
            status = "UNKNOWN"
            reason = f"SYMBOL_NOT_IN_MACRO_SNAPSHOT({sym_upper})"

        v_score = payload.get("volatility_risk_score")
        try:
            v_score_f = float(v_score) if v_score is not None else None
        except (TypeError, ValueError):
            v_score_f = None

        g_conv = conv_mults.get(sym_upper) if sym_upper in conv_mults else conv_mults.get(alias)
        try:
            g_conv_f = float(g_conv) if g_conv is not None else None
        except (TypeError, ValueError):
            g_conv_f = None

        return MacroResolution(
            macro_mode="External_Begonya_Macro",
            macro_source_type="EXTERNAL_SNAPSHOT" if status == "CAUSAL_EXTERNAL_OK" else status,
            status=status,
            bias=bias,
            gate_direction=gate_dir,
            decision_timestamp=dec_iso,
            macro_timestamp=snap_iso,
            causal_check_passed=(snap_ts <= dec_ts and status == "CAUSAL_EXTERNAL_OK"),
            primary_regime=str(payload.get("primary_regime") or "UNKNOWN"),
            volatility_risk_score=v_score_f,
            capital_preservation_mode=bool(payload.get("capital_preservation_mode", False)),
            gate_conviction=g_conv_f,
            gate_reason=str(reason) if reason is not None else None,
        )


def resolve_causal_macro(
    *,
    macro_mode: str,
    decision_time: Any,
    symbol: str = "",
    close_price: float | None = None,
    ema_200_price: float | None = None,
    external_timeline: CausalMacroTimeline | None = None,
    static_macro_bias: int | None = None,
) -> MacroResolution:
    """Unified causal macro resolver separating Autonomous, EMA200_Direction, and External_Begonya_Macro."""
    from stigma.strategy_identity import normalize_macro_mode

    dec_ts = parse_utc_timestamp(decision_time, naive_tz="UTC")
    dec_iso = format_utc_iso(dec_ts) if dec_ts is not None else (str(decision_time) if decision_time else None)
    norm_mode = normalize_macro_mode(macro_mode, legacy_begonya_target="External_Begonya_Macro")

    if norm_mode == "Autonomous":
        b = int(static_macro_bias) if (static_macro_bias is not None and int(static_macro_bias) in (-1, 0, 1)) else 0
        gd = "NEUTRAL_RANGE" if b == 0 else ("LONG_ONLY" if b > 0 else "SHORT_ONLY")
        return MacroResolution(
            macro_mode="Autonomous",
            macro_source_type="NONE",
            status="NEUTRAL_AUTONOMOUS" if b == 0 else "STATIC_OVERRIDE",
            bias=b,
            gate_direction=gd,
            decision_timestamp=dec_iso,
            macro_timestamp=None,
            causal_check_passed=True,
            primary_regime="AUTONOMOUS_NO_EXTERNAL_MACRO",
            volatility_risk_score=None,
            capital_preservation_mode=False,
            gate_conviction=None,
            gate_reason="AUTONOMOUS_MODE",
        )

    if norm_mode == "EMA200_Direction":
        if close_price is None or ema_200_price is None:
            return MacroResolution(
                macro_mode="EMA200_Direction",
                macro_source_type="UNKNOWN",
                status="UNKNOWN",
                bias=0,
                gate_direction="UNKNOWN",
                decision_timestamp=dec_iso,
                macro_timestamp=dec_iso,
                causal_check_passed=False,
                primary_regime="INTERNAL_PRICE_EMA200_FILTER",
                volatility_risk_score=None,
                capital_preservation_mode=False,
                gate_conviction=None,
                gate_reason="MISSING_CLOSE_OR_EMA200",
            )
        b = 1 if float(close_price) > float(ema_200_price) else -1
        return MacroResolution(
            macro_mode="EMA200_Direction",
            macro_source_type="INTERNAL_EMA200",
            status="INTERNAL_EMA200_ACTIVE",
            bias=b,
            gate_direction="INTERNAL_BULLISH" if b > 0 else "INTERNAL_BEARISH",
            decision_timestamp=dec_iso,
            macro_timestamp=dec_iso,
            causal_check_passed=True,
            primary_regime="INTERNAL_PRICE_EMA200_FILTER",
            volatility_risk_score=None,
            capital_preservation_mode=False,
            gate_conviction=None,
            gate_reason="CLOSE_VS_EMA200_DIRECTION_FILTER_NOT_EXTERNAL_MACRO",
        )

    # norm_mode == "External_Begonya_Macro"
    if external_timeline is None:
        return MacroResolution(
            macro_mode="External_Begonya_Macro",
            macro_source_type="NO_DATA",
            status="NO_DATA",
            bias=0,
            gate_direction="NO_DATA",
            decision_timestamp=dec_iso,
            macro_timestamp=None,
            causal_check_passed=False,
            primary_regime="NO_DATA",
            volatility_risk_score=None,
            capital_preservation_mode=False,
            gate_conviction=None,
            gate_reason="EXTERNAL_MACRO_TIMELINE_NOT_PROVIDED",
        )
    return external_timeline.resolve(symbol=symbol, decision_time=decision_time)


def load_macro_bias(
    path: str | Path | None = None,
    *,
    autonomous: bool = True,
    decision_time: Any = None,
    symbol: str = "",
    return_resolution: bool = False,
) -> int | tuple[int, MacroResolution]:
    """Load macro bias (-1, 0, +1) safely with strict causal timestamp validation when `decision_time` is provided.

    Backward-compatible when `decision_time is None` for legacy unit tests, while logging/returning
    `NO_DATA` / `UNKNOWN` if `decision_time` precedes the file's timestamp or timestamp is missing.
    """
    if autonomous or path is None:
        res = resolve_causal_macro(macro_mode="Autonomous", decision_time=decision_time, symbol=symbol)
        return (0, res) if return_resolution else 0

    target = Path(path)
    if not target.exists() or not target.is_file():
        logger.warning("Macro file '%s' does not exist; failing closed to neutral (0) [NO_DATA]", target)
        res = MacroResolution(
            macro_mode="External_Begonya_Macro",
            macro_source_type="NO_DATA",
            status="NO_DATA",
            bias=0,
            gate_direction="NO_DATA",
            decision_timestamp=str(decision_time) if decision_time is not None else None,
            macro_timestamp=None,
            causal_check_passed=False,
            primary_regime="NO_DATA",
            volatility_risk_score=None,
            capital_preservation_mode=False,
            gate_conviction=None,
            gate_reason="MACRO_FILE_NOT_FOUND",
        )
        return (0, res) if return_resolution else 0

    try:
        if target.suffix.lower() == ".jsonl":
            tl = CausalMacroTimeline.from_jsonl(target)
            if decision_time is None:
                logger.warning("JSONL macro timeline '%s' queried without decision_time; returning UNKNOWN/0", target)
                res = tl.resolve(symbol=symbol, decision_time=None)
                return (0, res) if return_resolution else 0
            res = tl.resolve(symbol=symbol, decision_time=decision_time)
            return (res.bias, res) if return_resolution else res.bias

        content = target.read_text(encoding="utf-8")
        data = json.loads(content)
        if not isinstance(data, dict):
            logger.warning("Macro file '%s' is not a JSON object; failing closed to 0 [UNKNOWN]", target)
            res = MacroResolution(
                macro_mode="External_Begonya_Macro",
                macro_source_type="UNKNOWN",
                status="UNKNOWN",
                bias=0,
                gate_direction="UNKNOWN",
                decision_timestamp=str(decision_time) if decision_time is not None else None,
                macro_timestamp=None,
                causal_check_passed=False,
                primary_regime="UNKNOWN",
                volatility_risk_score=None,
                capital_preservation_mode=False,
                gate_conviction=None,
                gate_reason="CORRUPT_JSON_ROOT",
            )
            return (0, res) if return_resolution else 0

        if decision_time is not None:
            tl = CausalMacroTimeline.from_single_file(target)
            res = tl.resolve(symbol=symbol, decision_time=decision_time)
            return (res.bias, res) if return_resolution else res.bias

        # Legacy path without decision_time (strictly for static CLI / backward-compatible unit test)
        if "macro_bias" in data:
            bias = int(data.get("macro_bias", 0))
            if bias in (-1, 0, 1):
                _, snap_iso = extract_snapshot_timestamp(data)
                res = MacroResolution(
                    macro_mode="External_Begonya_Macro",
                    macro_source_type="EXTERNAL_SNAPSHOT",
                    status="UNANCHORED_STATIC_SNAPSHOT",
                    bias=bias,
                    gate_direction="LONG_ONLY" if bias == 1 else ("SHORT_ONLY" if bias == -1 else "NEUTRAL_RANGE"),
                    decision_timestamp=None,
                    macro_timestamp=snap_iso,
                    causal_check_passed=False,
                    primary_regime=str(data.get("primary_regime", "UNKNOWN")),
                    volatility_risk_score=None,
                    capital_preservation_mode=bool(data.get("capital_preservation_mode", False)),
                    gate_conviction=None,
                    gate_reason="UNANCHORED_NO_DECISION_TIMESTAMP",
                )
                return (bias, res) if return_resolution else bias
        logger.warning("Macro bias value in '%s' missing or out of valid range {-1, 0, 1}; failing closed to 0", target)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        logger.warning("Failed to parse macro file '%s' (%s); failing closed to 0", target, exc)

    res_err = MacroResolution(
        macro_mode="External_Begonya_Macro",
        macro_source_type="UNKNOWN",
        status="UNKNOWN",
        bias=0,
        gate_direction="UNKNOWN",
        decision_timestamp=str(decision_time) if decision_time is not None else None,
        macro_timestamp=None,
        causal_check_passed=False,
        primary_regime="UNKNOWN",
        volatility_risk_score=None,
        capital_preservation_mode=False,
        gate_conviction=None,
        gate_reason="PARSE_OR_RANGE_ERROR",
    )
    return (0, res_err) if return_resolution else 0
