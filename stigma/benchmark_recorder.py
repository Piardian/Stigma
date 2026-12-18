"""Retrospective Benchmark & Causal Macro Gate Recorder for Stigma (StigmaProject).

Phase 1 Integrity & Attribution Hardening (Defects C & G):
1. Strict Macro Causality (`macro_timestamp <= decision_timestamp`):
   - Uses `CausalMacroTimeline` from `stigma.macro_gate`.
   - NEVER assigns a future snapshot (`macro_timestamp > event_time`) to historical trades or vetoes!
   - NEVER falls back to `timeline[0]` (earliest future snapshot) or `timeline[-1]` (latest snapshot)
     when `event_time` predates the snapshot archive or `event_time` is missing.
   - Missing or pre-archive macro context is explicitly recorded as `NO_DATA` or `UNKNOWN`.
2. Full Schema-v3 Trade Attribution:
   - Preserves `strategy_id`, `symbol`, `timeframe`, `strategy_mode`, `macro_mode`, `config_hash`,
     `entry_time`, `exit_time`, `gross_r`, `net_r`, `exit_reason`, and `execution_model`.
   - Legacy schema v1/v2 records with missing fields (`strategy_id`, `strategy_mode`, `macro_mode`,
     `config_hash`, `entry_time`) leave unknown fields explicitly as `None` (NEVER guessed or fabricated!)
     and are tallied in `historical_attribution_audit`.
3. watcher.log Backfill Integrity:
   - Legacy `ENTRY_DECISION` log lines lacking explicit `timeframe` or `macro_mode` record `None`
     instead of guessing `"H1" if sym == "BTCUSDT" else "M15"` or `"Begonya_Macro"`.
4. Honest Simulation & Non-Counterfactual Rejection Framing:
   - Declares `execution_environment = "OHLC_PAPER_SIMULATION_NOT_BROKER_FILLS"`.
   - Non-counterfactually verified vetoed bars are classified as `UNVERIFIED_FILTER_REJECTION`
     (and `UNVERIFIED_POTENTIAL_MISSED_OPPORTUNITY`), with `verified_counterfactual_correct_rejections_count = 0`
     unless explicitly verified against forward counterfactual price paths.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any

from stigma.config import load_research_config
from stigma.macro_gate import CausalMacroTimeline, parse_utc_timestamp

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_BENCHMARK_DIR = PROJECT_ROOT / "benchmark"
DEFAULT_REPORTS_DIR = PROJECT_ROOT / "reports"

MACRO_GATE_CANDIDATE_PATHS = (
    Path(r"C:\Users\piard\.gemini\antigravity\scratch\Begonya\shared\macro_bias_gate.json"),
    Path(r"C:\Users\piard\Desktop\Begonya00\shared\macro_bias_gate.json"),
    Path(r"C:\Users\piard\Desktop\Begonya00\macro_engine\gateways\macro_bias_gate.json"),
    PROJECT_ROOT / "data" / "macro_bias_gate.json",
)

ENTRY_DECISION_RE = re.compile(
    r"ENTRY_DECISION\s+"
    r"(?:strategy_id=(?P<strategy_id>\S+)\s+)?"
    r"symbol=(?P<symbol>\S+)\s+"
    r"(?:tf=(?P<tf>\S+)\s+)?"
    r"mode=(?P<mode>\S+)\s+"
    r"(?:macro=(?P<macro>\S+)\s+)?"
    r"bar=(?P<bar>.+?)\s+signal=(?P<signal>\S+)\s+reason=(?P<reason>\S+)"
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "":
            return default
        f = float(val)
        return default if f != f else f
    except Exception:
        return default


class BenchmarkRecorder:
    """Archives Begonya macro_bias_gate.json changes and syncs Stigma paper simulation & vetoes causally."""

    def __init__(
        self,
        benchmark_dir: Path | str | None = None,
        reports_dir: Path | str | None = None,
        macro_gate_path: Path | str | None = None,
    ) -> None:
        self.benchmark_dir = Path(benchmark_dir) if benchmark_dir else DEFAULT_BENCHMARK_DIR
        self.benchmark_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir = Path(reports_dir) if reports_dir else DEFAULT_REPORTS_DIR
        self._explicit_macro_gate_path = macro_gate_path is not None
        self.macro_gate_path = Path(macro_gate_path) if macro_gate_path else self._discover_macro_gate()
        self.risk_blocked_path = self.benchmark_dir / "risk_blocked_signals.jsonl"

        self.macro_history_path = self.benchmark_dir / "macro_gate_history.jsonl"
        self.rejected_path = self.benchmark_dir / "rejected_signals.jsonl"
        self.benchmark_records_path = self.benchmark_dir / "benchmark_records.json"
        self.macro_records_path = self.benchmark_dir / "macro_records.json"

        self._last_macro_sha256: str | None = self._load_last_macro_sha256()
        self._seen_rejection_keys: set[str] = set()
        self._rejected_rows_cache: list[dict[str, Any]] = []
        self._rejected_file_signature: tuple[int, int] | None = None
        self._macro_timeline_cache: CausalMacroTimeline = CausalMacroTimeline([])
        self._macro_file_signature: tuple[int, int] | None = None
        self._watcher_log_backfill_done = False
        self._reload_rejected_rows()

    @staticmethod
    def _discover_macro_gate() -> Path:
        env_override = os.environ.get("BEGONYA_MACRO_GATE_PATH")
        if env_override and Path(env_override).exists():
            return Path(env_override)
        existing = [p for p in MACRO_GATE_CANDIDATE_PATHS if p.exists() and p.is_file()]
        if existing:
            return max(existing, key=lambda p: p.stat().st_mtime)
        return MACRO_GATE_CANDIDATE_PATHS[0]

    def _load_last_macro_sha256(self) -> str | None:
        if not self.macro_history_path.exists():
            return None
        try:
            last_line = None
            with self.macro_history_path.open("r", encoding="utf-8") as fh:
                for line in fh:
                    if line.strip():
                        last_line = line
            return json.loads(last_line).get("sha256") if last_line else None
        except Exception:
            return None

    def _reload_rejected_rows(self) -> None:
        rows: list[dict[str, Any]] = []
        if self.rejected_path.exists():
            try:
                with self.rejected_path.open("r", encoding="utf-8") as fh:
                    for line in fh:
                        if line.strip():
                            rows.append(json.loads(line))
            except Exception:
                pass
        self._rejected_rows_cache = rows
        self._seen_rejection_keys = {
            str(row["dedup_key"]) for row in rows if row.get("dedup_key")
        }
        try:
            stat = self.rejected_path.stat()
            self._rejected_file_signature = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            self._rejected_file_signature = None

    def snapshot_macro_gate(self) -> dict[str, Any] | None:
        """Check Begonya macro_bias_gate.json and append to macro_gate_history.jsonl if changed."""
        if self._explicit_macro_gate_path:
            path = self.macro_gate_path  # never silently fall back to another file
        else:
            path = self.macro_gate_path if self.macro_gate_path.exists() else self._discover_macro_gate()
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(payload, dict):
            return None

        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        if digest != self._last_macro_sha256:
            now_iso = _now_iso()
            entry = {
                "recorded_at": now_iso,
                "macro_timestamp": now_iso,
                "source_path": str(path),
                "sha256": digest,
                "generated_at": payload.get("timestamp") or payload.get("generated_at"),
                "primary_regime": payload.get("primary_regime", "UNKNOWN"),
                "volatility_risk_score": payload.get("volatility_risk_score"),
                "capital_preservation_mode": payload.get("capital_preservation_mode", False),
                "execution_bias_gates": payload.get("execution_bias_gates", {}),
                "gate_conviction_multipliers": payload.get("gate_conviction_multipliers", {}),
                "payload": payload,
            }
            with self.macro_history_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            self._last_macro_sha256 = digest
        return payload

    def record_evaluation(
        self,
        symbol: str,
        timeframe: str,
        strategy_mode: str,
        macro_mode: str,
        bar_time: Any,
        decision: dict[str, Any],
        *,
        strategy_id: str | None = None,
        config_hash: str | None = None,
    ) -> bool:
        """Record a non-signal bar evaluation keyed uniquely by `strategy_id` + `bar_time` + `reason`."""
        if decision.get("signal") is not None:
            return False
        reason = str(decision.get("reason") or decision.get("veto") or "NO_SIGNAL")
        cfg_hash = config_hash or decision.get("config_hash") or load_research_config().config_hash
        id_prefix = strategy_id or f"{symbol.upper()}:{timeframe.upper()}:{strategy_mode.upper()}:{macro_mode}"
        dedup_key = f"{id_prefix}:{str(bar_time).strip()}:{reason}"
        if dedup_key in self._seen_rejection_keys:
            return False
        self._seen_rejection_keys.add(dedup_key)
        regime_info = decision.get("regime") if isinstance(decision.get("regime"), dict) else {}
        macro_res = decision.get("macro_resolution") if isinstance(decision.get("macro_resolution"), dict) else {}
        record = {
            "recorded_at": _now_iso(),
            "dedup_key": dedup_key,
            "strategy_id": strategy_id,
            "config_hash": cfg_hash,
            "symbol": symbol.upper(),
            "timeframe": timeframe.upper(),
            "strategy_mode": strategy_mode.upper(),
            "macro_mode": macro_mode,
            "macro_status": macro_res.get("status"),
            "macro_timestamp": macro_res.get("macro_timestamp"),
            "bar_time": str(bar_time),
            "reason": reason,
            "regime_label": regime_info.get("label"),
            "hurst": round(_safe_float(regime_info.get("hurst")), 4),
            "variance_ratio": round(_safe_float(regime_info.get("variance_ratio")), 4),
            "half_life": round(_safe_float(decision.get("half_life")), 4),
            "z_score": round(_safe_float(decision.get("z_score")), 4),
            "counterfactual_verified": False,
        }
        try:
            with self.rejected_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
            self._rejected_rows_cache.append(record)
            stat = self.rejected_path.stat()
            self._rejected_file_signature = (stat.st_mtime_ns, stat.st_size)
            return True
        except Exception:
            return False

    def record_risk_blocked_signal(
        self,
        *,
        strategy_id: str,
        symbol: str,
        timeframe: str,
        bar_time: Any,
        side: str | None,
        block_reason: str,
        detail: str | None = None,
        config_hash: str | None = None,
    ) -> bool:
        """Record a VALID strategy signal vetoed by a portfolio risk limit.

        This is NOT a strategy NO_SIGNAL / failure: stored in a dedicated ledger with
        category RISK_LIMIT_BLOCKED_VALID_SIGNAL, outside rejected_signals.jsonl.
        """
        rec = {
            "recorded_at": _now_iso(),
            "category": "RISK_LIMIT_BLOCKED_VALID_SIGNAL",
            "strategy_id": strategy_id,
            "symbol": symbol.upper(),
            "timeframe": timeframe.upper(),
            "bar_time": str(bar_time),
            "side": side,
            "block_reason": block_reason,
            "detail": detail,
            "config_hash": config_hash or load_research_config().config_hash,
            "strategy_signal_valid": True,
            "counted_as_strategy_failure": False,
        }
        try:
            with self.risk_blocked_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            return True
        except Exception:
            return False

    def _backfill_from_watcher_log(self) -> int:
        """Backfill watcher.log ENTRY_DECISION rows WITHOUT fabricating unknown timeframe or macro_mode."""
        if self._watcher_log_backfill_done:
            return 0
        watcher_log = self.reports_dir / "watcher.log"
        if not watcher_log.exists():
            self._watcher_log_backfill_done = True
            return 0
        added = 0
        try:
            with watcher_log.open("r", encoding="utf-8", errors="replace") as src, self.rejected_path.open("a", encoding="utf-8") as dst:
                for ln in src:
                    if "ENTRY_DECISION" not in ln:
                        continue
                    m = ENTRY_DECISION_RE.search(ln)
                    if not m or m.group("signal").lower() == "true":
                        continue
                    strat_id = m.group("strategy_id")
                    sym = m.group("symbol").upper()
                    tf_logged = m.group("tf").upper() if m.group("tf") else None
                    mode = m.group("mode").upper()
                    macro_logged = m.group("macro") if m.group("macro") else None
                    bar_str = m.group("bar").strip()
                    reason = m.group("reason").strip()
                    id_prefix = strat_id or f"{sym}:{tf_logged or 'UNKNOWN_TF'}:{mode}:{macro_logged or 'UNKNOWN_MACRO'}"
                    dedup_key = f"{id_prefix}:{bar_str}:{reason}"
                    if dedup_key in self._seen_rejection_keys:
                        continue
                    self._seen_rejection_keys.add(dedup_key)
                    rec = {
                        "recorded_at": _now_iso(),
                        "dedup_key": dedup_key,
                        "strategy_id": strat_id,
                        "symbol": sym,
                        "timeframe": tf_logged,  # None if legacy log line did not record timeframe!
                        "strategy_mode": mode,
                        "macro_mode": macro_logged,  # None if legacy log line did not record macro_mode!
                        "bar_time": bar_str,
                        "reason": reason,
                        "counterfactual_verified": False,
                        "attribution_note": (
                            None if (strat_id and tf_logged and macro_logged)
                            else "LEGACY_LOG_BACKFILL_MISSING_FIELDS_NOT_GUESSED"
                        ),
                    }
                    dst.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    self._rejected_rows_cache.append(rec)
                    added += 1
            self._watcher_log_backfill_done = True
            if added:
                stat = self.rejected_path.stat()
                self._rejected_file_signature = (stat.st_mtime_ns, stat.st_size)
        except Exception:
            pass
        return added

    def _load_macro_timeline(self) -> CausalMacroTimeline:
        try:
            stat = self.macro_history_path.stat()
            signature = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            signature = None
        if signature == self._macro_file_signature and signature is not None:
            return self._macro_timeline_cache
        self._macro_timeline_cache = CausalMacroTimeline.from_jsonl(self.macro_history_path)
        self._macro_file_signature = signature
        return self._macro_timeline_cache

    @staticmethod
    def _resolve_macro_for_event(
        symbol: str,
        side: str,
        event_time: Any,
        timeline: CausalMacroTimeline,
    ) -> dict[str, Any]:
        """Strictly causal macro lookup (`macro_timestamp <= decision_timestamp`).

        NEVER uses future snapshots (`timeline[0]` or `latest_macro`) for past events!
        Returns `NO_DATA` or `UNKNOWN` when no causal snapshot existed at `event_time`.
        """
        res = timeline.resolve(symbol=symbol, decision_time=event_time)
        if not res.causal_check_passed:
            return {
                "status": res.status,  # NO_DATA or UNKNOWN
                "causal_check_passed": False,
                "primary_regime": res.status,
                "volatility_risk_score": None,
                "capital_preservation_mode": False,
                "decision_timestamp": res.decision_timestamp,
                "snapshot_timestamp": res.macro_timestamp,
                "gate_direction": res.status,
                "gate_conviction": None,
                "gate_reason": res.gate_reason,
                "gate_alignment": res.status,
            }

        gate_dir = res.gate_direction
        side_upper = str(side or "").upper()
        if gate_dir == "LONG_ONLY" and side_upper == "LONG":
            alignment = "ALIGNED"
        elif gate_dir == "SHORT_ONLY" and side_upper == "SHORT":
            alignment = "ALIGNED"
        elif gate_dir == "NEUTRAL_RANGE":
            alignment = "NEUTRAL_RANGE_MEAN_REVERSION_OK"
        elif not side_upper:
            alignment = f"GATE_{gate_dir}"
        else:
            alignment = f"MISALIGNED_WITH_{gate_dir}"

        return {
            "status": res.status,
            "causal_check_passed": True,
            "primary_regime": res.primary_regime,
            "volatility_risk_score": res.volatility_risk_score,
            "capital_preservation_mode": res.capital_preservation_mode,
            "decision_timestamp": res.decision_timestamp,
            "snapshot_timestamp": res.macro_timestamp,
            "gate_direction": gate_dir,
            "gate_conviction": res.gate_conviction,
            "gate_reason": res.gate_reason,
            "gate_alignment": alignment,
        }

    @staticmethod
    def _diagnose_false_entry(trade: dict[str, Any], macro_ctx: dict[str, Any]) -> list[str]:
        reasons: list[str] = []
        exit_reason = str(trade.get("exit_reason", "")).lower()
        gross_r = _safe_float(trade.get("gross_r"), 0.0)
        net_r = _safe_float(trade.get("net_r"), 0.0)

        if "time_stop" in exit_reason:
            if gross_r >= 0 and net_r < 0:
                reasons.append(
                    f"COST_PROXY_DRAG_AT_TIME_STOP (gross_r={gross_r:+.2f}R, net_r={net_r:+.2f}R)"
                )
            else:
                reasons.append(
                    f"TIME_STOP_STALL (gross_r={gross_r:+.2f}R, net_r={net_r:+.2f}R)"
                )
        elif "gap_stop" in exit_reason:
            reasons.append(f"GAP_STOP_SIMULATED_OPEN (net_r={net_r:+.2f}R)")
        elif "stop" in exit_reason:
            reasons.append(f"FULL_STOP_LOSS (net_r={net_r:+.2f}R)")
        if not reasons:
            reasons.append(f"NON_POSITIVE_CLOSE (exit={exit_reason}, net_r={net_r:+.2f}R)")
        return reasons

    @staticmethod
    def _audit_trade_attribution(trade: dict[str, Any]) -> list[str]:
        """Identify missing attribution fields on historical v1/v2 records without guessing values."""
        missing: list[str] = []
        if not trade.get("strategy_id"):
            missing.append("missing_strategy_id")
        if not (trade.get("timeframe") or trade.get("tf")):
            missing.append("missing_timeframe")
        if not trade.get("strategy_mode"):
            missing.append("missing_strategy_mode")
        if not trade.get("macro_mode"):
            missing.append("missing_macro_mode")
        if not trade.get("config_hash"):
            missing.append("missing_config_hash")
        if not trade.get("entry_time"):
            missing.append("missing_entry_time")
        if not (trade.get("exit_time") or trade.get("time")):
            missing.append("missing_exit_time")
        return missing

    def sync(self) -> dict[str, Any]:
        """Synchronize Stigma performance_tracker.json, live_positions.json, watcher.log, and macro history."""
        latest_macro = self.snapshot_macro_gate()
        self._backfill_from_watcher_log()
        timeline = self._load_macro_timeline()
        try:
            stat = self.rejected_path.stat()
            signature = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            signature = None
        if signature != self._rejected_file_signature:
            self._reload_rejected_rows()

        perf_path = self.reports_dir / "performance_tracker.json"
        live_pos_path = self.reports_dir / "live_positions.json"
        pending_pos_path = self.reports_dir / "live_positions.pending.json"

        history: list[dict[str, Any]] = []
        perf_meta: dict[str, Any] = {}
        if perf_path.exists():
            try:
                raw_perf = json.loads(perf_path.read_text(encoding="utf-8"))
                history = list(raw_perf.get("history", []) or [])
                perf_meta = {k: v for k, v in raw_perf.items() if k != "history"}
            except Exception:
                pass

        active_positions: dict[str, Any] = {}
        for p_path in (live_pos_path, pending_pos_path):
            if p_path.exists():
                try:
                    data = json.loads(p_path.read_text(encoding="utf-8"))
                    if isinstance(data, dict):
                        active_positions.update(data)
                except Exception:
                    pass

        rejected_rows = self._rejected_rows_cache

        successful_entries: list[dict[str, Any]] = []
        false_entries: list[dict[str, Any]] = []
        pending_shadow: list[dict[str, Any]] = []
        unverified_filter_rejections: list[dict[str, Any]] = []
        verified_correct_rejections: list[dict[str, Any]] = []
        potential_missed_opportunities: list[dict[str, Any]] = []

        trades_with_macro: list[dict[str, Any]] = []
        rejections_with_macro: list[dict[str, Any]] = []

        attribution_defect_counts: dict[str, int] = {}
        legacy_incomplete_trades_count = 0
        fully_attributed_trades_count = 0
        causal_macro_matched_trades = 0
        no_data_macro_trades = 0

        for idx, trade in enumerate(history, start=1):
            sym = str(trade.get("symbol", "")).upper() or None
            side = str(trade.get("side", "")).upper() or None
            # DO NOT guess unknown fields on legacy records!
            tf_raw = trade.get("timeframe") if trade.get("timeframe") is not None else trade.get("tf")
            strat_id = trade.get("strategy_id")  # None for legacy v1/v2
            strat_mode = trade.get("strategy_mode")  # None for legacy v1
            macro_mode = trade.get("macro_mode")  # None for legacy v1
            cfg_hash = trade.get("config_hash")  # None for legacy v1/v2
            entry_time = trade.get("entry_time")  # None for legacy v1
            signal_time = trade.get("signal_time")
            exit_time = trade.get("exit_time") if trade.get("exit_time") is not None else trade.get("time")
            exec_model = (
                trade.get("execution_model")
                if trade.get("execution_model") is not None
                else "OHLC_PAPER_SIMULATION_LEGACY"
            )

            missing_fields = self._audit_trade_attribution(trade)
            if missing_fields:
                legacy_incomplete_trades_count += 1
                for mf in missing_fields:
                    attribution_defect_counts[mf] = attribution_defect_counts.get(mf, 0) + 1
            else:
                fully_attributed_trades_count += 1

            # Macro causality must be evaluated at DECISION / ENTRY time if known;
            # if a legacy v1 record only has `exit_time` (`time`), use `exit_time` as upper bound
            # ONLY if entry_time/signal_time is absent, and record `decision_time_source`.
            decision_ref_time = signal_time or entry_time or exit_time
            decision_time_source = (
                "signal_time" if signal_time else ("entry_time" if entry_time else "exit_time_fallback_legacy_v1")
            )
            macro_ctx = self._resolve_macro_for_event(sym or "", side or "", decision_ref_time, timeline)
            macro_ctx["decision_time_source"] = decision_time_source
            if macro_ctx.get("causal_check_passed"):
                causal_macro_matched_trades += 1
            else:
                no_data_macro_trades += 1

            net_r = _safe_float(trade.get("net_r"), 0.0)
            gross_r = _safe_float(trade.get("gross_r"), net_r)
            net_pnl = _safe_float(trade.get("net_pnl"), 0.0)

            item = {
                "trade_seq": idx,
                "schema_version": trade.get("schema_version", 1),
                "strategy_id": strat_id,
                "symbol": sym,
                "timeframe": tf_raw,
                "strategy_mode": strat_mode,
                "macro_mode": macro_mode,
                "config_hash": cfg_hash,
                "execution_model": exec_model,
                "actual_broker_fill": False,
                "side": side,
                "signal_time": signal_time,
                "entry_time": entry_time,
                "exit_time": exit_time,
                "entry": _safe_float(trade.get("entry")),
                "exit": _safe_float(trade.get("exit")),
                "gross_r": round(gross_r, 4),
                "net_r": round(net_r, 4),
                "net_pnl": round(net_pnl, 2),
                "exit_reason": trade.get("exit_reason"),
                "missing_attribution_fields": missing_fields,
                "macro_context": macro_ctx,
            }
            if net_r > 0:
                item["classification"] = "SIMULATED_POSITIVE_NET_R_CLOSE"
                successful_entries.append(item)
            else:
                item["classification"] = "SIMULATED_NON_POSITIVE_NET_R_CLOSE"
                item["error_diagnosis"] = self._diagnose_false_entry(item, macro_ctx)
                false_entries.append(item)
            trades_with_macro.append(item)

        for key, pos in active_positions.items():
            sym = str(pos.get("symbol", "")).upper()
            side = str(pos.get("side", "")).upper()
            ev_time = pos.get("signal_time") or pos.get("entry_time")
            macro_ctx = self._resolve_macro_for_event(sym, side, ev_time, timeline)
            pending_shadow.append({
                "key": key,
                "strategy_id": pos.get("strategy_id"),
                "symbol": sym,
                "timeframe": pos.get("timeframe"),
                "strategy_mode": pos.get("strategy_mode"),
                "macro_mode": pos.get("macro_mode"),
                "config_hash": pos.get("config_hash"),
                "execution_model": pos.get("execution_model", "OHLC_PAPER_SIMULATION"),
                "actual_broker_fill": False,
                "status": pos.get("status", "OPEN"),
                "side": side,
                "entry": _safe_float(pos.get("entry")),
                "stop_loss": _safe_float(pos.get("stop_loss")),
                "tp1": _safe_float(pos.get("tp1")),
                "tp2": _safe_float(pos.get("tp2")),
                "bars_held": int(_safe_float(pos.get("bars_held"), 0)),
                "entry_time": pos.get("entry_time"),
                "signal_time": pos.get("signal_time"),
                "macro_context": macro_ctx,
            })

        missed_reason_keywords = ("TRENDING_SLOPE_VETO", "YZ_VOL_NOT_EXPANDING", "INSUFFICIENT_VELOCITY", "MACRO")
        for r in rejected_rows[-1000:]:
            sym = str(r.get("symbol", "")).upper()
            bar_time = r.get("bar_time")
            reason = str(r.get("reason", "")).upper()
            macro_ctx = self._resolve_macro_for_event(sym, "", bar_time, timeline)
            is_cf_verified = bool(r.get("counterfactual_verified", False))
            rec = {
                **r,
                "counterfactual_verified": is_cf_verified,
                "macro_context": macro_ctx,
            }
            if any(k in reason for k in missed_reason_keywords):
                rec["classification"] = "UNVERIFIED_POTENTIAL_MISSED_OPPORTUNITY"
                potential_missed_opportunities.append(rec)
            elif is_cf_verified and r.get("counterfactual_outcome") == "WOULD_HAVE_LOST":
                rec["classification"] = "COUNTERFACTUALLY_VERIFIED_CORRECT_REJECTION"
                verified_correct_rejections.append(rec)
            else:
                rec["classification"] = "UNVERIFIED_FILTER_REJECTION"
                unverified_filter_rejections.append(rec)
            rejections_with_macro.append(rec)

        total_closed = len(successful_entries) + len(false_entries)
        net_r = round(sum(t["net_r"] for t in trades_with_macro), 4)
        gross_r_sum = round(sum(t["gross_r"] for t in trades_with_macro), 4)
        net_pnl_sum = round(sum(t["net_pnl"] for t in trades_with_macro), 2)
        win_rate = round((len(successful_entries) / total_closed * 100.0), 2) if total_closed > 0 else 0.0

        rejection_reasons_breakdown: dict[str, int] = {}
        legacy_unattributed_rejections = 0
        for r in rejected_rows:
            rsn = str(r.get("reason") or "UNKNOWN")
            rejection_reasons_breakdown[rsn] = rejection_reasons_breakdown.get(rsn, 0) + 1
            if not r.get("strategy_id"):
                legacy_unattributed_rejections += 1

        exit_reasons_breakdown: dict[str, int] = {}
        for t in trades_with_macro:
            er = str(t.get("exit_reason") or "UNKNOWN")
            exit_reasons_breakdown[er] = exit_reasons_breakdown.get(er, 0) + 1

        historical_attribution_audit = {
            "total_historical_trades": total_closed,
            "fully_attributed_schema_v3_trades": fully_attributed_trades_count,
            "legacy_incomplete_trades": legacy_incomplete_trades_count,
            "missing_field_counts": attribution_defect_counts,
            "causal_macro_matched_trades": causal_macro_matched_trades,
            "no_data_or_pre_archive_macro_trades": no_data_macro_trades,
            "legacy_unattributed_rejection_rows": legacy_unattributed_rejections,
            "policy": (
                "UNKNOWN_HISTORICAL_FIELDS_LEFT_NULL_NEVER_GUESSED; "
                "FUTURE_MACRO_SNAPSHOTS_NEVER_ASSIGNED_TO_PAST_TRADES; "
                "OHLC_SIMULATION_RESULTS_ARE_NOT_BROKER_FILLS; "
                "UNVERIFIED_FILTER_REJECTIONS_ARE_NOT_COUNTERFACTUAL_WINS"
            ),
        }

        benchmark_payload = {
            "project": "STIGMA",
            "schema_version": "phase1-attribution-v3",
            "execution_environment": "OHLC_PAPER_SIMULATION_NOT_BROKER_FILLS",
            "actual_broker_fills_included": False,
            "updated_at": _now_iso(),
            "reports_dir": str(self.reports_dir),
            "historical_attribution_audit": historical_attribution_audit,
            "summary": {
                "execution_model": "OHLC_PAPER_SIMULATION",
                "actual_broker_fill": False,
                "total_closed_trades": total_closed,
                "successful_entries_count": len(successful_entries),
                "false_entries_count": len(false_entries),
                "pending_shadow_count": len(pending_shadow),
                "total_rejected_evaluations": len(rejected_rows),
                "verified_counterfactual_correct_rejections_count": len(verified_correct_rejections),
                "unverified_filter_rejections_sample_count": len(unverified_filter_rejections),
                "unverified_potential_missed_opportunities_sample_count": len(potential_missed_opportunities),
                "win_rate_pct": win_rate,
                "cumulative_gross_r": gross_r_sum,
                "cumulative_net_r": net_r,
                "cumulative_net_pnl": net_pnl_sum,
                "exit_reasons_breakdown": exit_reasons_breakdown,
                "rejection_reasons_breakdown": rejection_reasons_breakdown,
                "performance_tracker_meta": perf_meta,
            },
            "categories": {
                "successful_entries": successful_entries,
                "false_entries": false_entries,
                "verified_correct_rejections": verified_correct_rejections[-250:],
                "unverified_filter_rejections": unverified_filter_rejections[-250:],
                "missed_opportunities": potential_missed_opportunities[-250:],
                "pending_Shadow": pending_shadow,
            },
        }

        macro_payload = {
            "project": "STIGMA",
            "schema_version": "phase1-causal-macro-v3",
            "causality_rule": "macro_timestamp <= decision_timestamp (strictly enforced; future snapshots blocked)",
            "updated_at": _now_iso(),
            "macro_gate_source": str(self.macro_gate_path),
            "macro_history_snapshots_count": len(timeline),
            "latest_macro_snapshot": {
                "timestamp": (latest_macro or {}).get("timestamp") or (latest_macro or {}).get("generated_at"),
                "primary_regime": (latest_macro or {}).get("primary_regime", "UNKNOWN"),
                "volatility_risk_score": (latest_macro or {}).get("volatility_risk_score"),
                "capital_preservation_mode": (latest_macro or {}).get("capital_preservation_mode", False),
                "execution_bias_gates": (latest_macro or {}).get("execution_bias_gates", {}),
                "gate_conviction_multipliers": (latest_macro or {}).get("gate_conviction_multipliers", {}),
            },
            "historical_attribution_audit": historical_attribution_audit,
            "trades_with_macro": trades_with_macro,
            "rejections_with_macro_sample": rejections_with_macro[-200:],
        }

        self.benchmark_records_path.write_text(
            json.dumps(benchmark_payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        self.macro_records_path.write_text(
            json.dumps(macro_payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return benchmark_payload
