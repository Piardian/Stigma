"""Phase 1 final-gap tests: scanner gating, macro timezone, effective config, tracker strictness."""
import json
from datetime import datetime, timezone

import pytest

from stigma.config import compute_config_hash, load_research_config
from stigma.macro_gate import CausalMacroTimeline, parse_utc_timestamp
from stigma.walk_forward import (
    DEFAULT_SCANNER_ALLOWED_STATUSES,
    classify_strategy_record_status,
    load_and_filter_strategy_registry,
)


def test_default_scanner_excludes_leaked_whitelist():
    assert "HISTORICAL_WHITELIST_LEAKED_OOS" not in DEFAULT_SCANNER_ALLOWED_STATUSES
    assert "DISCOVERY_CANDIDATE" not in DEFAULT_SCANNER_ALLOWED_STATUSES


def test_bare_dict_fails_closed():
    spec = dict(source="BINANCE", symbol="BTCUSDT", timeframe="H1", strategy_mode="OU_ONLY", mode="Autonomous")
    assert classify_strategy_record_status(spec) == "DISCOVERY_CANDIDATE"


def test_real_registry_default_runs_only_forward_candidates():
    runnable, diag = load_and_filter_strategy_registry("reports/whitelist.json")
    assert runnable, "expected FORWARD_CANDIDATE entries"
    assert all(s["lifecycle_status"] == "FORWARD_CANDIDATE" for s in runnable)
    assert not any(s["symbol"] == "USDJPY" and s["timeframe"] == "M15" and s["strategy_mode"] == "MOM_ONLY" for s in runnable)
    assert diag["runnable_count"] == len(runnable)


def test_naive_timestamp_rejected_without_declared_tz():
    assert parse_utc_timestamp("2026-11-10 10:00:00") is None
    assert parse_utc_timestamp("2026-11-10T10:00:00Z") == datetime(2026, 11, 10, 10, tzinfo=timezone.utc).timestamp()
    ist = parse_utc_timestamp("2026-11-10 10:00:00", naive_tz="Europe/Istanbul")
    assert ist == datetime(2026, 11, 10, 7, tzinfo=timezone.utc).timestamp()


def _write(tmp_path, payload):
    p = tmp_path / "macro_bias_gate.json"
    p.write_text(json.dumps(payload))
    return p


def test_begonya_naive_timestamp_is_istanbul_and_causal(tmp_path):
    payload = {"timestamp": "2026-11-10 10:00:00", "primary_regime": "RISK_ON",
               "execution_bias_gates": {"SPX": "LONG_ONLY"}}
    tl = CausalMacroTimeline.from_single_file(_write(tmp_path, payload))
    assert len(tl) == 1
    # snapshot = 07:00 UTC. A decision at 06:59 UTC must NOT see it (would leak if naive treated as UTC).
    early = tl.resolve(symbol="NAS100", decision_time="2026-11-10T06:59:00+00:00")
    assert early.status == "NO_DATA" and not early.causal_check_passed
    ok = tl.resolve(symbol="NAS100", decision_time="2026-11-10T07:00:00+00:00")
    assert ok.causal_check_passed


def test_unknown_source_naive_timestamp_not_assumed_utc(tmp_path):
    tl = CausalMacroTimeline.from_single_file(_write(tmp_path, {"macro_bias": 1, "timestamp": "2026-11-10 10:00:00"}))
    assert len(tl) == 0
    res = tl.resolve(symbol="NAS100", decision_time="2026-11-10T12:00:00+00:00")
    assert res.bias == 0 and res.status in ("NO_DATA", "UNKNOWN")


def test_env_overrides_enter_effective_config_and_hash(monkeypatch):
    monkeypatch.delenv("SL_COOLDOWN_BARS", raising=False)
    monkeypatch.delenv("MAX_SAME_CURRENCY_EXPOSURE", raising=False)
    base = load_research_config()
    monkeypatch.setenv("SL_COOLDOWN_BARS", "7")
    monkeypatch.setenv("MAX_SAME_CURRENCY_EXPOSURE", "5")
    over = load_research_config()
    assert over.data["risk"]["sl_cooldown_bars"] == 7
    assert over.data["risk"]["max_same_currency_exposure"] == 5
    assert over.config_hash != base.config_hash
    monkeypatch.delenv("SL_COOLDOWN_BARS")
    monkeypatch.delenv("MAX_SAME_CURRENCY_EXPOSURE")
    assert load_research_config().config_hash == base.config_hash


def test_position_engine_reads_config():
    from stigma.position_engine import advance_position, fill_next_open
    cfg = json.loads(json.dumps(load_research_config().data))
    sig = {"side": "LONG", "entry": 100.0, "stop_loss": 99.0, "tp1": 101.0, "tp2": 102.0, "max_hold_bars": 4}

    def run(mult):
        c = json.loads(json.dumps(cfg))
        c["risk"]["extend_hold_multiplier"] = mult
        pos = fill_next_open(sig, {"open": 100.0, "time": "2026-01-01 00:00:00"})
        for k in range(1, 20):
            r = advance_position(pos, {"open": 100.2, "high": 100.6, "low": 100.1, "close": 100.55,
                                       "time": f"2026-01-01 {k:02d}:00:00"}, config=c)
            if r:
                return r["bars"]
    assert run(1) == 4 and run(3) == 12


def test_ambiguous_two_arg_lookup_does_not_match_other_strategy(tmp_path):
    from stigma.execution_notifier import LivePerformanceTracker, LivePositionTracker
    t = LivePositionTracker(tmp_path / "p.json", LivePerformanceTracker(tmp_path / "perf.json"))
    sig = {"symbol": "BTCUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "side": "LONG", "entry": 100.0,
           "stop_loss": 99.0, "tp1": 101.0, "tp2": 102.0, "risk": 1.0, "bar_time": "2026-01-01 00:00:00"}
    t.open_position(sig)
    assert t.has_position("BTCUSDT", "OU_ONLY", timeframe="H1")
    assert not t.has_position("BTCUSDT", "OU_ONLY")  # default M15 must not match the H1 position
    assert not t.has_position("BTCUSDT", "OU_ONLY", timeframe="H1", macro_mode="EMA200_Direction")


def test_explicit_missing_macro_path_no_fallback(tmp_path):
    from stigma.benchmark_recorder import BenchmarkRecorder
    rec = BenchmarkRecorder(benchmark_dir=tmp_path / "b", reports_dir=tmp_path / "r",
                            macro_gate_path=tmp_path / "missing.json")
    assert rec.snapshot_macro_gate() is None
    assert not (tmp_path / "b" / "macro_gate_history.jsonl").exists()


def test_risk_blocked_signal_ledger_is_separate(tmp_path):
    from stigma.benchmark_recorder import BenchmarkRecorder
    rec = BenchmarkRecorder(benchmark_dir=tmp_path / "b", reports_dir=tmp_path / "r",
                            macro_gate_path=tmp_path / "missing.json")
    assert rec.record_risk_blocked_signal(strategy_id="X", symbol="EURUSD", timeframe="H1",
                                          bar_time="t", side="LONG", block_reason="CURRENCY_LIMIT_VETO")
    row = json.loads((tmp_path / "b" / "risk_blocked_signals.jsonl").read_text().splitlines()[0])
    assert row["category"] == "RISK_LIMIT_BLOCKED_VALID_SIGNAL" and row["counted_as_strategy_failure"] is False
    assert not (tmp_path / "b" / "rejected_signals.jsonl").exists() or \
        (tmp_path / "b" / "rejected_signals.jsonl").read_text() == ""
