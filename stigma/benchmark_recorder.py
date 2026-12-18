"""Retrospective Benchmark & Macro Gate Recorder for Stigma (StigmaProject).

Provides Begonya/CLT-compatible retrospective recording of:
1. Macro Gate History (`benchmark/macro_gate_history.jsonl`) — full archival of
   every Begonya `macro_bias_gate.json` change (`primary_regime`, `execution_bias_gates`,
   `gate_conviction_multipliers`, `deterministic_gate_reasons`, sha256 fingerprint).
2. Rejected & Vetoed Bar Evaluations (`benchmark/rejected_signals.jsonl` + backfilled
   from `reports/watcher.log` `ENTRY_DECISION` entries).
3. 5-Category Benchmark Records (`benchmark/benchmark_records.json`):
   - `successful_entries`: Closed positions with net_r > 0
   - `false_entries`: Closed positions with net_r <= 0 + root-cause diagnosis
   - `correct_rejections`: Vetoed bar evaluations (`RANDOM_WALK_VETO`, `STRATEGY_MODE_VETO`,
     `SESSION_CLOSED`, `YZ_VOL_NOT_EXPANDING`, etc.)
   - `missed_opportunities`: Vetoed evaluations where econometrics were strong or
     blocked only by `TRENDING_SLOPE_VETO` / `MACRO_VETO` / `INSUFFICIENT_VELOCITY`
   - `pending_Shadow`: Active or `PENDING_NEXT_OPEN` positions in `reports/live_positions.json`
4. Macro Attribution (`benchmark/macro_records.json`).
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
from typing import Any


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
    r"ENTRY_DECISION\s+symbol=(?P<symbol>\S+)\s+mode=(?P<mode>\S+)\s+bar=(?P<bar>.+?)\s+signal=(?P<signal>\S+)\s+reason=(?P<reason>\S+)"
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_ts(value: Any) -> float | None:
    if not value:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except Exception:
        return None


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        if val is None or val == "":
            return default
        f = float(val)
        return default if f != f else f
    except Exception:
        return default


class BenchmarkRecorder:
    """Archives Begonya macro_bias_gate.json changes and syncs Stigma performance & vetoes."""

    def __init__(
        self,
        benchmark_dir: Path | str | None = None,
        reports_dir: Path | str | None = None,
        macro_gate_path: Path | str | None = None,
    ) -> None:
        self.benchmark_dir = Path(benchmark_dir) if benchmark_dir else DEFAULT_BENCHMARK_DIR
        self.benchmark_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir = Path(reports_dir) if reports_dir else DEFAULT_REPORTS_DIR
        self.macro_gate_path = Path(macro_gate_path) if macro_gate_path else self._discover_macro_gate()

        self.macro_history_path = self.benchmark_dir / "macro_gate_history.jsonl"
        self.rejected_path = self.benchmark_dir / "rejected_signals.jsonl"
        self.benchmark_records_path = self.benchmark_dir / "benchmark_records.json"
        self.macro_records_path = self.benchmark_dir / "macro_records.json"

        self._last_macro_sha256: str | None = self._load_last_macro_sha256()
        self._seen_rejection_keys: set[str] = set()
        self._rejected_rows_cache: list[dict[str, Any]] = []
        self._rejected_file_signature: tuple[int, int] | None = None
        self._macro_timeline_cache: list[tuple[float, dict[str, Any]]] = []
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

    def _load_seen_rejection_keys(self) -> set[str]:
        keys: set[str] = set()
        if not self.rejected_path.exists():
            return keys
        try:
            with self.rejected_path.open("r", encoding="utf-8") as fh:
                for ln in fh:
                    if not ln.strip():
                        continue
                    rec = json.loads(ln)
                    k = rec.get("dedup_key")
                    if k:
                        keys.add(str(k))
        except Exception:
            pass
        return keys

    def _reload_rejected_rows(self) -> None:
        """Load rejection history once and refresh only when another writer changes it."""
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
            entry = {
                "recorded_at": _now_iso(),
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
    ) -> bool:
        """Record a non-signal bar evaluation with full econometrics (z_score, hurst, vr, half_life)."""
        if decision.get("signal") is not None:
            return False
        reason = str(decision.get("reason") or decision.get("veto") or "NO_SIGNAL")
        dedup_key = f"{symbol.upper()}:{strategy_mode.upper()}:{str(bar_time).strip()}:{reason}"
        if dedup_key in self._seen_rejection_keys:
            return False
        self._seen_rejection_keys.add(dedup_key)
        regime_info = decision.get("regime") if isinstance(decision.get("regime"), dict) else {}
        record = {
            "recorded_at": _now_iso(),
            "dedup_key": dedup_key,
            "symbol": symbol.upper(),
            "timeframe": timeframe.upper(),
            "strategy_mode": strategy_mode.upper(),
            "macro_mode": macro_mode,
            "bar_time": str(bar_time),
            "reason": reason,
            "regime_label": regime_info.get("label"),
            "hurst": round(_safe_float(regime_info.get("hurst")), 4),
            "variance_ratio": round(_safe_float(regime_info.get("variance_ratio")), 4),
            "half_life": round(_safe_float(regime_info.get("half_life")), 4),
            "z_score": round(_safe_float(decision.get("z_score")), 4),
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

    def _backfill_from_watcher_log(self) -> int:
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
                    sym = m.group("symbol").upper()
                    mode = m.group("mode").upper()
                    bar_str = m.group("bar").strip()
                    reason = m.group("reason").strip()
                    dedup_key = f"{sym}:{mode}:{bar_str}:{reason}"
                    if dedup_key in self._seen_rejection_keys:
                        continue
                    self._seen_rejection_keys.add(dedup_key)
                    rec = {
                        "recorded_at": _now_iso(), "dedup_key": dedup_key,
                        "symbol": sym, "timeframe": "H1" if sym == "BTCUSDT" else "M15",
                        "strategy_mode": mode, "macro_mode": "Begonya_Macro",
                        "bar_time": bar_str, "reason": reason,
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

    def _load_macro_timeline(self) -> list[tuple[float, dict[str, Any]]]:
        try:
            stat = self.macro_history_path.stat()
            signature = (stat.st_mtime_ns, stat.st_size)
        except OSError:
            signature = None
        if signature == self._macro_file_signature:
            return self._macro_timeline_cache
        timeline: list[tuple[float, dict[str, Any]]] = []
        if self.macro_history_path.exists():
            try:
                with self.macro_history_path.open("r", encoding="utf-8") as fh:
                    for line in fh:
                        if not line.strip():
                            continue
                        item = json.loads(line)
                        payload = item.get("payload") or {}
                        ts = _parse_ts(item.get("generated_at")) or _parse_ts(item.get("recorded_at")) or 0.0
                        timeline.append((ts, payload))
            except Exception:
                pass
        timeline.sort(key=lambda x: x[0])
        self._macro_timeline_cache = timeline
        self._macro_file_signature = signature
        return self._macro_timeline_cache

    @staticmethod
    def _resolve_macro_for_event(
        symbol: str,
        side: str,
        event_time: Any,
        timeline: list[tuple[float, dict[str, Any]]],
        fallback_payload: dict[str, Any] | None,
    ) -> dict[str, Any]:
        payload = fallback_payload or {}
        ev_ts = _parse_ts(event_time)
        if timeline and ev_ts is not None:
            chosen = timeline[0][1]
            for ts, snap in timeline:
                if ts <= ev_ts:
                    chosen = snap
                else:
                    break
            payload = chosen
        elif timeline:
            payload = timeline[-1][1]

        sym_upper = str(symbol or "").upper()
        alias_map = {"BTCUSDT": "BTC", "BTCUSD": "BTC", "NAS100": "SPX", "US100": "SPX"}
        alias_key = alias_map.get(sym_upper, sym_upper)
        exec_gates = payload.get("execution_bias_gates") or payload.get("deterministic_execution_bias_gates") or {}
        conv_mults = payload.get("gate_conviction_multipliers") or {}
        gate_reasons = payload.get("deterministic_gate_reasons") or {}

        gate_dir = str(exec_gates.get(sym_upper) or exec_gates.get(alias_key) or "NEUTRAL_RANGE").upper()
        gate_conf = conv_mults.get(sym_upper) or conv_mults.get(alias_key)
        gate_reason = gate_reasons.get(sym_upper) or gate_reasons.get(alias_key)

        side_upper = str(side or "").upper()
        if gate_dir == "LONG_ONLY" and side_upper == "LONG":
            alignment = "ALIGNED"
        elif gate_dir == "SHORT_ONLY" and side_upper == "SHORT":
            alignment = "ALIGNED"
        elif gate_dir == "NEUTRAL_RANGE":
            alignment = "NEUTRAL_RANGE_MEAN_REVERSION_OK"
        else:
            alignment = f"GATE_{gate_dir}"

        return {
            "primary_regime": payload.get("primary_regime", "UNKNOWN"),
            "volatility_risk_score": payload.get("volatility_risk_score"),
            "capital_preservation_mode": payload.get("capital_preservation_mode", False),
            "snapshot_timestamp": payload.get("timestamp") or payload.get("generated_at"),
            "gate_direction": gate_dir,
            "gate_conviction": gate_conf,
            "gate_reason": gate_reason,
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
                    f"COMMISSION_DRAG_AT_TIME_STOP (Brüt R={gross_r:+.2f}R pozitif/yatay iken Time-Stop'ta komisyon neti negatife çevirdi: {net_r:+.2f}R)"
                )
            else:
                reasons.append(
                    f"TIME_STOP_MEAN_REVERSION_STALL (Dinamik vade dolana kadar hedefe ulaşamadı: Brüt={gross_r:+.2f}R, Net={net_r:+.2f}R)"
                )
        elif "gap_stop" in exit_reason:
            reasons.append(f"GAP_STOP_SLIPPAGE (Açılış gap'i ile stop çalıştı: Net={net_r:+.2f}R)")
        elif "stop" in exit_reason:
            reasons.append(f"FULL_STOP_LOSS (Kalman/OU bandı kırıldı, SL çalıştı: Net={net_r:+.2f}R)")
        if not reasons:
            reasons.append(f"NON_POSITIVE_CLOSE (exit={exit_reason}, Net={net_r:+.2f}R)")
        return reasons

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
        correct_rejections: list[dict[str, Any]] = []
        missed_opportunities: list[dict[str, Any]] = []

        trades_with_macro: list[dict[str, Any]] = []
        rejections_with_macro: list[dict[str, Any]] = []

        for idx, trade in enumerate(history, start=1):
            sym = str(trade.get("symbol", "")).upper()
            side = str(trade.get("side", "")).upper()
            ev_time = trade.get("time")
            net_r = _safe_float(trade.get("net_r"), 0.0)
            gross_r = _safe_float(trade.get("gross_r"), net_r)
            net_pnl = _safe_float(trade.get("net_pnl"), 0.0)
            macro_ctx = self._resolve_macro_for_event(sym, side, ev_time, timeline, latest_macro)

            item = {
                "trade_seq": idx,
                "symbol": sym,
                "timeframe": trade.get("tf", "M15"),
                "side": side,
                "entry": _safe_float(trade.get("entry")),
                "exit": _safe_float(trade.get("exit")),
                "gross_r": round(gross_r, 4),
                "net_r": round(net_r, 4),
                "net_pnl": round(net_pnl, 2),
                "exit_reason": trade.get("exit_reason"),
                "exit_time": ev_time,
                "macro_context": macro_ctx,
            }
            if net_r > 0:
                item["classification"] = "SUCCESSFUL_ENTRY"
                successful_entries.append(item)
            else:
                item["classification"] = "FALSE_ENTRY"
                item["error_diagnosis"] = self._diagnose_false_entry(item, macro_ctx)
                false_entries.append(item)
            trades_with_macro.append(item)

        for key, pos in active_positions.items():
            sym = str(pos.get("symbol", "")).upper()
            side = str(pos.get("side", "")).upper()
            ev_time = pos.get("entry_time") or pos.get("signal_time")
            macro_ctx = self._resolve_macro_for_event(sym, side, ev_time, timeline, latest_macro)
            pending_shadow.append({
                "key": key,
                "symbol": sym,
                "timeframe": pos.get("timeframe", "M15"),
                "strategy_mode": pos.get("strategy_mode"),
                "status": pos.get("status", "OPEN"),
                "side": side,
                "entry": _safe_float(pos.get("entry")),
                "stop_loss": _safe_float(pos.get("stop_loss")),
                "tp1": _safe_float(pos.get("tp1")),
                "tp2": _safe_float(pos.get("tp2")),
                "bars_held": int(_safe_float(pos.get("bars_held"), 0)),
                "entry_time": ev_time,
                "macro_context": macro_ctx,
            })

        missed_reason_keywords = ("TRENDING_SLOPE_VETO", "YZ_VOL_NOT_EXPANDING", "INSUFFICIENT_VELOCITY", "MACRO")
        for r in rejected_rows[-1000:]:
            sym = str(r.get("symbol", "")).upper()
            bar_time = r.get("bar_time")
            reason = str(r.get("reason", "")).upper()
            macro_ctx = self._resolve_macro_for_event(sym, "", bar_time, timeline, latest_macro)
            rec = {**r, "macro_context": macro_ctx}
            if any(k in reason for k in missed_reason_keywords):
                rec["classification"] = "POTENTIAL_MISSED_OPPORTUNITY"
                missed_opportunities.append(rec)
            else:
                rec["classification"] = "CORRECT_REJECTION"
                correct_rejections.append(rec)
            rejections_with_macro.append(rec)

        total_closed = len(successful_entries) + len(false_entries)
        net_r = round(sum(t["net_r"] for t in trades_with_macro), 4)
        gross_r_sum = round(sum(t["gross_r"] for t in trades_with_macro), 4)
        net_pnl_sum = round(sum(t["net_pnl"] for t in trades_with_macro), 2)
        win_rate = round((len(successful_entries) / total_closed * 100.0), 2) if total_closed > 0 else 0.0

        rejection_reasons_breakdown: dict[str, int] = {}
        for r in rejected_rows:
            rsn = str(r.get("reason") or "UNKNOWN")
            rejection_reasons_breakdown[rsn] = rejection_reasons_breakdown.get(rsn, 0) + 1

        exit_reasons_breakdown: dict[str, int] = {}
        for t in trades_with_macro:
            er = str(t.get("exit_reason") or "UNKNOWN")
            exit_reasons_breakdown[er] = exit_reasons_breakdown.get(er, 0) + 1

        benchmark_payload = {
            "project": "STIGMA",
            "updated_at": _now_iso(),
            "reports_dir": str(self.reports_dir),
            "summary": {
                "total_closed_trades": total_closed,
                "successful_entries_count": len(successful_entries),
                "false_entries_count": len(false_entries),
                "pending_shadow_count": len(pending_shadow),
                "total_rejected_evaluations": len(rejected_rows),
                "correct_rejections_count": len(correct_rejections),
                "missed_opportunities_count": len(missed_opportunities),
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
                "correct_rejections": correct_rejections[-250:],
                "missed_opportunities": missed_opportunities[-250:],
                "pending_Shadow": pending_shadow,
            },
        }

        macro_payload = {
            "project": "STIGMA",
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
