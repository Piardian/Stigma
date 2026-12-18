"""Phase 1 Research Integrity & Isolation Verification Test Suite.

Covers all 7 mandatory Phase 1 categories:
  A. Strategy Identity & Tracker Isolation (collision tests across TF, macro_mode, source, config_hash; legacy quarantine)
  B. Timeframe Propagation (M15 vs H1 dynamic_time_stop propagation through decision, backtest, scanner; anti-silent-fallback)
  C. Macro Causality (`macro_timestamp <= decision_timestamp`, blocking future snapshots, EMA200 vs External separation, NO_DATA/UNKNOWN)
  D. Walk-Forward Integrity (OOS & Full leakage block in model selection, post-selection OOS audit warnings)
  E. Whitelist & Discovery Separation (DISCOVERY_CANDIDATE/HISTORICAL_REJECTED blocked from scanner, honest counts)
  F. Configuration Consistency (single source of truth in `configs/research.json`, deterministic `config_hash`, drift rejection)
  G. Benchmark Attribution (schema v3 full attribution, legacy null preservation without guessing, unverified rejection labeling, OHLC simulation framing)
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

import run_pipeline as pipeline
from benchmark_reporter import generate_markdown_report
from run_matrix import evaluate_wf_split
from scripts.build_full_universe import build_separated_registry
from stigma.backtest_engine import backtest
from stigma.benchmark_recorder import BenchmarkRecorder
from stigma.config import (
    DEFAULT_RESEARCH_CONFIG,
    compute_config_hash,
    load_research_config,
    validate_research_config,
)
from stigma.decision import evaluate_closed_bar, evaluate_feature_window, prepare_decision_window
from stigma.execution_notifier import (
    LivePerformanceTracker,
    LivePositionTracker,
    SignalDeduplicator,
    format_trade_close_message,
    format_trade_open_message,
)
from stigma.macro_gate import CausalMacroTimeline, load_macro_bias, resolve_causal_macro
from stigma.quant_engine import calculate_hurst_vr, dynamic_time_stop, estimate_ou_half_life, evaluate_stigma_trigger
from stigma.strategy_identity import (
    build_strategy_identity,
    is_canonical_strategy_id,
    normalize_macro_mode,
    normalize_timeframe,
)
from stigma.walk_forward import (
    audit_locked_oos,
    classify_strategy_record_status,
    load_and_filter_strategy_registry,
    select_walk_forward_candidate,
)


def _make_ohlc(n: int = 200, freq: str = "15min", seed: int = 123) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-10-05 08:00:00", periods=n, freq=freq, tz="UTC")
    c = 100.0 + np.cumsum(rng.normal(0.0, 0.08, n))
    o = c + rng.normal(0.0, 0.02, n)
    h = np.maximum(o, c) + 0.15
    l = np.minimum(o, c) - 0.15
    return pd.DataFrame({"open": o, "high": h, "low": l, "close": c}, index=idx)


# =====================================================================
# A. STRATEGY IDENTITY & TRACKER ISOLATION
# =====================================================================

def test_strategy_identity_uniqueness_across_all_dimensions():
    """Distinct symbol, timeframe, strategy_mode, macro_mode, source, model_version, or config_hash must yield unique strategy_id."""
    base_kw = dict(
        symbol="NAS100",
        timeframe="M15",
        strategy_mode="OU_ONLY",
        macro_mode="Autonomous",
        source="MT5",
        model_version="v1",
        config_hash="abcdef0123456789",
    )
    id_base = build_strategy_identity(**base_kw)
    assert is_canonical_strategy_id(id_base.strategy_id)

    variants = [
        {**base_kw, "symbol": "USDJPY"},
        {**base_kw, "timeframe": "H1"},
        {**base_kw, "strategy_mode": "MOM_ONLY"},
        {**base_kw, "macro_mode": "EMA200_Direction"},
        {**base_kw, "macro_mode": "External_Begonya_Macro"},
        {**base_kw, "source": "BINANCE"},
        {**base_kw, "model_version": "v2"},
        {**base_kw, "config_hash": "9999990123456789"},
    ]
    seen = {id_base.strategy_id}
    for v in variants:
        ident = build_strategy_identity(**v)
        assert is_canonical_strategy_id(ident.strategy_id)
        assert ident.strategy_id not in seen, f"Collision detected for {v}"
        seen.add(ident.strategy_id)


def test_deduplicator_and_tracker_isolation_no_cross_blocking(tmp_path):
    """Two strategies sharing (NAS100, OU_ONLY) with different macro modes or timeframes must NEVER block each other's signals, positions, cursors, or SL cooldowns."""
    perf = LivePerformanceTracker(tmp_path / "perf.json")
    tracker = LivePositionTracker(tmp_path / "pos.json", perf)
    dedup = SignalDeduplicator()

    id_auto_m15 = build_strategy_identity(
        symbol="NAS100", timeframe="M15", strategy_mode="OU_ONLY", macro_mode="Autonomous", source="MT5"
    )
    id_ema_m15 = build_strategy_identity(
        symbol="NAS100", timeframe="M15", strategy_mode="OU_ONLY", macro_mode="EMA200_Direction", source="MT5"
    )
    id_auto_h1 = build_strategy_identity(
        symbol="NAS100", timeframe="H1", strategy_mode="OU_ONLY", macro_mode="Autonomous", source="MT5"
    )

    bar_ts = "2026-11-10 10:00:00+00:00"
    # 1. Deduplicator isolation
    assert dedup.should_emit(id_auto_m15, bar_ts) is True
    assert dedup.should_emit(id_auto_m15, bar_ts) is False  # exact duplicate blocked
    assert dedup.should_emit(id_ema_m15, bar_ts) is True    # different macro_mode NOT blocked!
    assert dedup.should_emit(id_auto_h1, bar_ts) is True    # different timeframe NOT blocked!

    # 2. Cursor isolation
    tracker.mark_evaluated(id_auto_m15, "2026-11-10 10:15:00+00:00")
    tracker.mark_evaluated(id_auto_h1, "2026-11-10 10:00:00+00:00")
    assert tracker.last_evaluated(id_auto_m15) == "2026-11-10 10:15:00+00:00"
    assert tracker.last_evaluated(id_auto_h1) == "2026-11-10 10:00:00+00:00"
    assert tracker.last_evaluated(id_ema_m15) is None

    # 3. Concurrent active positions across same symbol + strategy_mode but different macro_mode & timeframe
    base_sig = dict(
        side="LONG", entry=20000.0, stop_loss=19900.0, tp1=20115.0, tp2=20200.0,
        risk=100.0, max_hold_bars=20, bar_time=bar_ts,
    )
    sig_auto_m15 = {**base_sig, **id_auto_m15.to_dict()}
    sig_ema_m15 = {**base_sig, **id_ema_m15.to_dict()}
    sig_auto_h1 = {**base_sig, **id_auto_h1.to_dict()}

    tracker.open_position(sig_auto_m15, units=1.0, cost_price=4.0)
    tracker.open_position(sig_ema_m15, units=1.0, cost_price=4.0)
    tracker.queue_position(sig_auto_h1, units=1.0, cost_price=4.0)

    assert tracker.has_position(id_auto_m15) is True
    assert tracker.has_position(id_ema_m15) is True
    assert tracker.has_position(id_auto_h1) is True

    # 4. Stop-loss on id_auto_m15 triggers SL cooldown ONLY for id_auto_m15, leaving id_ema_m15 and id_auto_h1 free
    sl_candle = {"open": 19980.0, "high": 19990.0, "low": 19880.0, "close": 19890.0, "time": "2026-11-10 10:15:00+00:00"}
    closed, _ = tracker.update_candle(id_auto_m15, sl_candle)
    assert closed is not None and closed["exit_reason"] == "stop"

    ok_auto, rsn_auto = tracker.check_sl_cooldown(id_auto_m15, "2026-11-10 10:30:00+00:00")
    assert ok_auto is False and "SL_COOLDOWN_ACTIVE" in rsn_auto
    assert tracker.check_sl_cooldown(id_ema_m15, "2026-11-10 10:30:00+00:00") == (True, None)
    assert tracker.check_sl_cooldown(id_auto_h1, "2026-11-10 10:30:00+00:00") == (True, None)
    assert tracker.has_position(id_ema_m15) is True


def test_legacy_non_canonical_tracker_keys_quarantined_non_destructively(tmp_path):
    """Legacy 2-part keys (e.g. 'NAS100:OU_ONLY') in cursors/cooldowns/positions are quarantined into .quarantine.json without deleting them."""
    pos_path = tmp_path / "live_positions.json"
    cur_path = tmp_path / "live_positions.cursors.json"
    cd_path = tmp_path / "live_positions.cooldowns.json"

    pos_path.write_text(json.dumps({"NAS100:OU_ONLY": {"symbol": "NAS100", "side": "LONG", "entry": 20000.0}}), encoding="utf-8")
    cur_path.write_text(json.dumps({"NAS100:OU_ONLY": "2026-12-09 07:45:00+00:00"}), encoding="utf-8")
    cd_path.write_text(json.dumps({"NAS100:OU_ONLY": "2026-12-09T08:45:00+00:00"}), encoding="utf-8")

    perf = LivePerformanceTracker(tmp_path / "perf.json")
    tracker = LivePositionTracker(pos_path, perf)

    assert tracker.active_positions == {}
    assert tracker.cursors == {}
    assert tracker.cooldowns == {}

    q_path = tmp_path / "live_positions.quarantine.json"
    assert q_path.exists()
    q_data = json.loads(q_path.read_text(encoding="utf-8"))
    assert "NAS100:OU_ONLY" in q_data["active_positions"]
    assert "NAS100:OU_ONLY" in q_data["cursors"]
    assert "NAS100:OU_ONLY" in q_data["cooldowns"]


def test_scanner_runs_multiple_strategies_same_symbol_mode_independently(tmp_path, monkeypatch):
    """End-to-end integration test: scanner evaluates NAS100 M15 OU Autonomous and NAS100 M15 OU EMA200_Direction in the same pass without collision."""
    df = _make_ohlc(180, freq="15min")
    reg_file = tmp_path / "whitelist.json"
    reg_file.write_text(json.dumps({
        "forward_candidates": [
            {"source": "MT5", "symbol": "NAS100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "lifecycle_status": "FORWARD_CANDIDATE"},
            {"source": "MT5", "symbol": "NAS100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "EMA200_Direction", "lifecycle_status": "FORWARD_CANDIDATE"},
        ]
    }), encoding="utf-8")

    def fake_decision(history, **kwargs):
        tf = kwargs.get("timeframe")
        mm = kwargs.get("macro_mode")
        sig = dict(
            side="LONG", entry=20000.0, stop_loss=19900.0, tp1=20115.0, tp2=20200.0,
            risk=100.0, max_hold_bars=dynamic_time_stop(10.0, timeframe=tf),
            regime="OU_MEAN_REVERSION", hurst=0.40, variance_ratio=0.85, half_life=10.0,
        )
        return dict(
            signal=sig, reason="SUCCESS",
            macro_resolution={"macro_mode": mm, "macro_source_type": "NONE", "status": "OK", "macro_timestamp": None},
            regime={"label": "OU_MEAN_REVERSION", "hurst": 0.40, "variance_ratio": 0.85},
            half_life=10.0, kalman_level=20000.0, atr=70.0, z_score=-2.4,
        )

    monkeypatch.setattr(pipeline, "fetch_mt5", lambda *a, **k: df)
    monkeypatch.setattr(pipeline, "evaluate_live_entry", fake_decision)

    perf = LivePerformanceTracker(tmp_path / "perf.json")
    tracker = LivePositionTracker(tmp_path / "pos.json", perf)
    dedup = SignalDeduplicator()

    signals, last_times = pipeline.scan_whitelisted_strategies(
        reg_file, deduplicator=dedup, position_tracker=tracker, send_alerts=False, verbose=False
    )
    assert len(signals) == 2
    assert len({s["strategy_id"] for s in signals}) == 2
    assert len(tracker.active_positions) == 2
    assert len(last_times) == 2


# =====================================================================
# B. TIMEFRAME PROPAGATION
# =====================================================================

def test_timeframe_propagation_m15_vs_h1_through_decision_and_trigger():
    """M15 and H1 must produce distinct dynamic_time_stop values across quant_engine, decision, and backtest; invalid timeframes fail closed."""
    # For half_life = 10.0:
    # M15 -> clip(3.0 * 10.0, 16, 48) = 30 bars
    # H1  -> clip(2.0 * 10.0, 6, 24)  = 20 bars
    assert dynamic_time_stop(10.0, timeframe="M15") == 30
    assert dynamic_time_stop(10.0, timeframe="H1") == 20

    # Invalid timeframe must raise ValueError instead of silently defaulting to H1!
    with pytest.raises(ValueError, match="Unsupported timeframe"):
        dynamic_time_stop(10.0, timeframe="H4")
    with pytest.raises(ValueError, match="Timeframe mismatch"):
        normalize_timeframe(timeframe="M15", timeframe_minutes=60)

    # Verify evaluate_stigma_trigger propagates timeframe to max_hold_bars
    common_trig = dict(
        regime="OU_MEAN_REVERSION",
        hurst=0.40,
        variance_ratio=0.85,
        half_life=10.0,
        z_score=[-2.50, -2.30, -2.02],
        level=[100.0, 100.0, 100.0],
        velocity=[0.0, 0.0, 0.0],
        innovation_std=[1.0, 1.0, 1.0],
        atr=[1.0, 1.0, 1.0],
        open_=[98.0, 98.0, 98.0],
        close=[98.1, 98.2, 98.8],
        high_=[98.2, 98.3, 98.9],
        low_=[97.8, 97.8, 97.9],
    )
    sig_m15 = evaluate_stigma_trigger(**common_trig, timeframe="M15")
    sig_h1 = evaluate_stigma_trigger(**common_trig, timeframe="H1")
    assert sig_m15["max_hold_bars"] == 30
    assert sig_m15["timeframe"] == "M15"
    assert sig_h1["max_hold_bars"] == 20
    assert sig_h1["timeframe"] == "H1"


def test_evaluate_feature_window_propagates_m15_from_timeframe_minutes(monkeypatch):
    """Regression test for Phase 1 Defect B: passing timeframe_minutes=15 into evaluate_closed_bar MUST propagate timeframe='M15' to evaluate_stigma_trigger (previously dropped!)."""
    import stigma.decision as dec_mod

    captured_timeframes = []
    orig_trigger = dec_mod.evaluate_stigma_trigger

    def spy_trigger(*args, **kwargs):
        captured_timeframes.append(kwargs.get("timeframe"))
        return orig_trigger(*args, **kwargs)

    monkeypatch.setattr(dec_mod, "evaluate_stigma_trigger", spy_trigger)
    monkeypatch.setattr(dec_mod, "calculate_hurst_vr", lambda *a, **k: type("R", (), {"label": "OU_MEAN_REVERSION", "hurst": 0.40, "variance_ratio": 0.85})())
    monkeypatch.setattr(dec_mod, "estimate_ou_half_life", lambda *a, **k: {"valid": True, "half_life": 10.0, "alpha": 0.0, "phi": -0.067})

    df_m15 = _make_ohlc(180, freq="15min")
    res_m15 = evaluate_closed_bar(df_m15, session_type="all", strategy_mode="OU_ONLY", timeframe_minutes=15)
    assert res_m15["timeframe"] == "M15"
    assert res_m15["timeframe_minutes"] == 15

    df_h1 = _make_ohlc(180, freq="1h")
    res_h1 = evaluate_closed_bar(df_h1, session_type="all", strategy_mode="OU_ONLY", timeframe_minutes=60)
    assert res_h1["timeframe"] == "H1"
    assert res_h1["timeframe_minutes"] == 60

    assert captured_timeframes == ["M15", "H1"]

    # Backtest metadata propagation check
    bt_m15 = backtest(df_m15, session_type="all", strategy_mode="OU_ONLY", timeframe="M15")
    bt_h1 = backtest(df_h1, session_type="all", strategy_mode="OU_ONLY", timeframe="H1")
    assert bt_m15["timeframe"] == "M15" and bt_m15["timeframe_minutes"] == 15
    assert bt_h1["timeframe"] == "H1" and bt_h1["timeframe_minutes"] == 60


# =====================================================================
# C. MACRO CAUSALITY
# =====================================================================

def test_macro_causality_blocks_future_snapshots_and_marks_no_data(tmp_path):
    """External macro lookup strictly enforces macro_timestamp <= decision_timestamp; future snapshots return NO_DATA (bias=0)."""
    hist_jsonl = tmp_path / "macro_gate_history.jsonl"
    snap1 = {
        "recorded_at": "2026-11-09T17:35:00+00:00",
        "payload": {
            "timestamp": "2026-11-09T17:35:00+00:00",
            "primary_regime": "Regime_Nov09",
            "execution_bias_gates": {"USDJPY": "SHORT_ONLY", "SPX": "LONG_ONLY"},
        },
    }
    snap2 = {
        "recorded_at": "2026-11-15T12:00:00+00:00",
        "payload": {
            "timestamp": "2026-11-15T12:00:00+00:00",
            "primary_regime": "Regime_Nov15",
            "execution_bias_gates": {"USDJPY": "LONG_ONLY", "SPX": "SHORT_ONLY"},
        },
    }
    # Also include a corrupt un-timestamped entry to ensure it is NOT assigned ts=0.0!
    snap_corrupt = {"payload": {"primary_regime": "Poison_Zero_Timestamp", "execution_bias_gates": {"USDJPY": "LONG_ONLY"}}}

    hist_jsonl.write_text(
        "\n".join(json.dumps(x) for x in (snap1, snap2, snap_corrupt)) + "\n",
        encoding="utf-8",
    )

    tl = CausalMacroTimeline.from_jsonl(hist_jsonl)
    assert len(tl) == 2  # un-timestamped entry rejected!

    # 1. Decision BEFORE Nov 9 (e.g. Oct 20, 2026) -> MUST NOT receive Nov 9 snapshot!
    oct20 = tl.resolve(symbol="USDJPY", decision_time="2026-10-20T12:00:00+00:00")
    assert oct20.status == "NO_DATA"
    assert oct20.causal_check_passed is False
    assert oct20.bias == 0
    assert oct20.macro_timestamp is None

    # 2. Decision AT/AFTER Nov 9 but BEFORE Nov 15 -> receives snap1 (SHORT_ONLY -> -1)
    nov10 = tl.resolve(symbol="USDJPY", decision_time="2026-11-10T08:00:00+00:00")
    assert nov10.status == "CAUSAL_EXTERNAL_OK"
    assert nov10.causal_check_passed is True
    assert nov10.bias == -1
    assert nov10.primary_regime == "Regime_Nov09"

    # 3. Exact boundary macro_timestamp == decision_timestamp -> permitted
    nov15_exact = tl.resolve(symbol="USDJPY", decision_time="2026-11-15T12:00:00+00:00")
    assert nov15_exact.status == "CAUSAL_EXTERNAL_OK"
    assert nov15_exact.bias == 1
    assert nov15_exact.primary_regime == "Regime_Nov15"

    # 4. Unknown symbol in valid snapshot -> UNKNOWN (bias=0)
    unk_sym = tl.resolve(symbol="UNLISTEDXYZ", decision_time="2026-11-15T12:00:00+00:00")
    assert unk_sym.status == "UNKNOWN"
    assert unk_sym.bias == 0

    # 5. Missing decision_time -> UNKNOWN
    no_ts = tl.resolve(symbol="USDJPY", decision_time=None)
    assert no_ts.status == "UNKNOWN"
    assert no_ts.causal_check_passed is False


def test_ema200_direction_separated_from_external_begonya_macro():
    """EMA200_Direction is explicitly labeled INTERNAL_EMA200 and never confused with External_Begonya_Macro."""
    ema_res = resolve_causal_macro(
        macro_mode="EMA200_Direction",
        decision_time="2026-11-10T10:00:00+00:00",
        symbol="NAS100",
        close_price=20100.0,
        ema_200_price=20000.0,
    )
    assert ema_res.macro_mode == "EMA200_Direction"
    assert ema_res.macro_source_type == "INTERNAL_EMA200"
    assert ema_res.bias == 1

    ext_missing = resolve_causal_macro(
        macro_mode="External_Begonya_Macro",
        decision_time="2026-11-10T10:00:00+00:00",
        symbol="NAS100",
        close_price=20100.0,
        ema_200_price=20000.0,
        external_timeline=None,  # No external data!
    )
    assert ext_missing.macro_mode == "External_Begonya_Macro"
    assert ext_missing.status == "NO_DATA"
    assert ext_missing.bias == 0  # Does NOT silently fall back to EMA200!


# =====================================================================
# D. WALK-FORWARD INTEGRITY (OOS & FULL LEAKAGE PREVENTION)
# =====================================================================

def test_walk_forward_selection_blocks_oos_and_full_leakage():
    """Model selection must depend strictly on Train+Val; negative Train/Val cannot be rescued by huge OOS or Full PnL."""
    # Case 1: Passing _forbidden_oos or _forbidden_full raises immediately
    with pytest.raises(ValueError, match="WALK_FORWARD_LEAKAGE_VIOLATION"):
        select_walk_forward_candidate(
            train_metrics={"trades": 40, "net_pnl": 100.0, "profit_factor": 1.4},
            val_metrics={"trades": 15, "net_pnl": 50.0, "profit_factor": 1.3, "max_drawdown_pct": 0.05},
            timeframe="M15",
            _forbidden_oos={"trades": 20, "net_pnl": 500.0, "profit_factor": 2.5},
        )

    # Case 2: Reproduce Phase 5 leakage bug (`USDJPY_M15_MOM_ONLY` had negative Train PnL -4.82,
    # rescued by OOS +12.23 making Full +2.29). Under Phase 1, it MUST be REJECTED!
    leaked_candidate_verdict = select_walk_forward_candidate(
        train_metrics={"trades": 72, "net_pnl": -4.82, "profit_factor": 0.93},
        val_metrics={"trades": 17, "net_pnl": -5.12, "profit_factor": 0.85, "max_drawdown_pct": 0.02},
        timeframe="M15",
    )
    assert leaked_candidate_verdict.selection_status == "REJECTED"
    assert leaked_candidate_verdict.oos_inspected_for_selection is False
    assert leaked_candidate_verdict.full_inspected_for_selection is False

    # Even if OOS had +9999 PnL and PF 5.0, post-selection audit refuses promotion!
    oos_audit = audit_locked_oos(
        selection_verdict=leaked_candidate_verdict,
        oos_metrics={"trades": 25, "net_pnl": 9999.0, "profit_factor": 5.0, "max_drawdown_pct": 0.01},
        timeframe="M15",
        num_hypotheses_tested=56,
        historical_oos_already_reused=True,
    )
    assert oos_audit["oos_audit_outcome"] == "NOT_ELIGIBLE_FAILED_TRAIN_VAL_SELECTION"
    assert oos_audit["confirmed_positive_edge"] is False
    assert any("HISTORICAL_OOS_CONTAMINATED" in w for w in oos_audit["bias_and_power_warnings"])
    assert any("MULTIPLE_TESTING_SELECTION_BIAS" in w for w in oos_audit["bias_and_power_warnings"])

    # Case 3: Changing OOS returns cannot change `selection_verdict` in `evaluate_wf_split`
    df1 = _make_ohlc(600, freq="15min", seed=77)
    df2 = df1.copy()
    # Mutate ONLY the final 20% (OOS slice: index 480..600)
    df2.iloc[485:] = df2.iloc[485:] * 1.25
    cost = {"spread": 0.01, "commission": 0.01, "slippage": 0.01}
    wf1 = evaluate_wf_split(df1, cost, timeframe="M15", session_type="all", strategy_mode="OU_ONLY")
    wf2 = evaluate_wf_split(df2, cost, timeframe="M15", session_type="all", strategy_mode="OU_ONLY")
    assert "full" not in wf1  # Leaked `full` split removed from matrix evaluation!
    assert wf1["selection_verdict"] == wf2["selection_verdict"]


# =====================================================================
# E. WHITELIST & DISCOVERY SEPARATION
# =====================================================================

def test_whitelist_and_discovery_separation_blocks_unapproved_from_scanner(tmp_path, monkeypatch):
    """Scanner must block DISCOVERY_CANDIDATE, HISTORICAL_REJECTED, and 0-trade fabricated WHITELISTED entries."""
    reg_path = tmp_path / "registry.json"
    reg_path.write_text(json.dumps({
        "whitelisted_strategies": [
            # 1. Legacy 0-trade fabricated entry from old build_full_universe.py -> must be caught as DISCOVERY_CANDIDATE & blocked!
            {
                "identifier": "DOGEUSDT_H1_OU_ONLY_Autonomous",
                "symbol": "DOGEUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE",
                "oos_metrics": {"trades": 0, "net_pnl": 0.0},
                "train_metrics": {"trades": 0, "net_pnl": 0.0},
                "full_metrics": {"trades": 0, "net_pnl": 0.0},
                "status": "WHITELISTED",
                "audit_notes": "Activated under Stigma full universe portfolio expansion.",
            },
            # 2. Explicit HISTORICAL_REJECTED -> blocked!
            {
                "identifier": "EURUSD_M15_MOM_ONLY_Autonomous",
                "symbol": "EURUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5",
                "lifecycle_status": "HISTORICAL_REJECTED",
            },
            # 3. Valid FORWARD_CANDIDATE -> permitted!
            {
                "identifier": "NAS100_M15_OU_ONLY_Autonomous",
                "symbol": "NAS100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5",
                "lifecycle_status": "FORWARD_CANDIDATE",
            },
        ]
    }), encoding="utf-8")

    runnable, diag = load_and_filter_strategy_registry(reg_path)
    assert diag["total_entries"] == 3
    assert diag["runnable_count"] == 1
    assert diag["blocked_from_scanner_count"] == 2
    assert diag["status_counts"]["DISCOVERY_CANDIDATE"] == 1
    assert diag["status_counts"]["HISTORICAL_REJECTED"] == 1
    assert diag["status_counts"]["FORWARD_CANDIDATE"] == 1
    assert diag["confirmed_positive_edge_count"] == 0
    assert runnable[0]["symbol"] == "NAS100"

    # Verify build_separated_registry preserves REJECTED and INCONCLUSIVE from historical matrix
    hist_matrix_file = tmp_path / "walk_forward_matrix.json"
    hist_matrix_file.write_text(json.dumps({
        "EURUSD_M15_OU_ONLY_Autonomous": {
            "status": "REJECTED", "symbol": "EURUSD", "timeframe": "M15",
            "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5",
            "walk_forward": {"oos": {"trades": 17, "net_pnl": -0.10}},
        },
        "CADCHF_M15_OU_ONLY_Autonomous": {
            "status": "INCONCLUSIVE", "symbol": "CADCHF", "timeframe": "M15",
            "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5",
            "walk_forward": {"oos": {"trades": 1, "net_pnl": 0.0}},
        },
    }), encoding="utf-8")
    built = build_separated_registry(tmp_path)
    assert built["confirmed_positive_edge"] == "NONE"
    assert built["summary"]["confirmed_positive_edge_count"] == 0
    assert built["summary"]["historical_rejected_count"] == 1
    assert built["summary"]["historical_inconclusive_count"] == 1
    assert built["summary"]["discovery_candidates_count"] > 50


# =====================================================================
# F. CONFIGURATION CONSISTENCY
# =====================================================================

def test_configuration_single_source_of_truth_and_hash_sensitivity(tmp_path):
    """Changing thresholds in config alters behavior and config_hash; legacy drifted list schema is rejected."""
    loaded = load_research_config()
    assert len(loaded.config_hash) == 64
    assert loaded.data["mean_reversion"]["half_life_max"] == 40.0
    assert loaded.data["random_walk_veto"] == {"hurst_min": 0.47, "hurst_max": 0.53, "vr_min": 0.95, "vr_max": 1.05}

    # 1. Legacy drifted config format (`"random_walk_veto": [0.46, 0.54]`) must fail validation loudly
    drifted_file = tmp_path / "drifted_research.json"
    drifted_file.write_text(json.dumps({"random_walk_veto": [0.46, 0.54], "live_execution_enabled": False}), encoding="utf-8")
    with pytest.raises(ValueError, match="Legacy drifted config format"):
        load_research_config(drifted_file, use_cache=False)

    # 2. Safety lock: live_execution_enabled=True must be rejected
    unsafe_cfg = copy.deepcopy(DEFAULT_RESEARCH_CONFIG)
    unsafe_cfg["live_execution_enabled"] = True
    with pytest.raises(ValueError, match="live_execution_enabled must be False"):
        validate_research_config(unsafe_cfg)

    # 3. Changing half_life_max and hurst thresholds in config directly governs engine behavior and changes config_hash
    rng = np.random.default_rng(42)
    x = np.zeros(4000)
    for i in range(1, 4000):
        x[i] = 0.970 * x[i - 1] + rng.normal(0, 0.05)  # phi ~ -0.030 < -0.02, half-life ~ 22.8 bars
    res_default = estimate_ou_half_life(x, config=loaded.data)
    assert res_default["valid"] is True and 15.0 < res_default["half_life"] <= 40.0

    tight_cfg = copy.deepcopy(loaded.data)
    tight_cfg["mean_reversion"]["half_life_max"] = 10.0
    assert compute_config_hash(tight_cfg) != loaded.config_hash
    res_tight = estimate_ou_half_life(x, config=tight_cfg)
    assert res_tight["valid"] is False

    # Also verify calculate_hurst_vr reads classification bounds from config
    r_anti = np.zeros(500)
    white = rng.normal(0, 0.01, 500)
    for i in range(1, 500):
        r_anti[i] = -0.55 * r_anti[i - 1] + white[i]
    y_anti = 100.0 + np.cumsum(r_anti)
    reg_def = calculate_hurst_vr(y_anti[-100:], config=loaded.data)
    assert reg_def.label == "OU_MEAN_REVERSION"

    impossible_mr_cfg = copy.deepcopy(loaded.data)
    impossible_mr_cfg["mean_reversion"]["hurst_strict_max"] = 0.01
    impossible_mr_cfg["mean_reversion"]["hurst_combo_max"] = 0.01
    reg_blocked = calculate_hurst_vr(y_anti[-100:], config=impossible_mr_cfg)
    assert reg_blocked.label != "OU_MEAN_REVERSION"


# =====================================================================
# G. BENCHMARK ATTRIBUTION
# =====================================================================

def test_benchmark_attribution_schema_v3_and_legacy_honesty(tmp_path):
    """BenchmarkRecorder preserves legacy nulls without guessing, blocks future macro attribution, separates unverified rejections, and labels OHLC simulation honestly."""
    rep_dir = tmp_path / "reports"
    bm_dir = tmp_path / "benchmark"
    rep_dir.mkdir()
    bm_dir.mkdir()

    # Macro snapshot recorded on Nov 9, 2026
    (bm_dir / "macro_gate_history.jsonl").write_text(
        json.dumps({
            "recorded_at": "2026-11-09T17:35:32+00:00",
            "payload": {
                "timestamp": "2026-11-09T17:35:32+00:00",
                "primary_regime": "Nov9_Regime",
                "execution_bias_gates": {"USDJPY": "SHORT_ONLY", "SPX": "LONG_ONLY"},
            },
        }) + "\n",
        encoding="utf-8",
    )

    # Legacy watcher.log line WITHOUT tf or macro_mode -> must NOT guess "M15" or "Begonya_Macro"!
    (rep_dir / "watcher.log").write_text(
        "2026-10-21 10:00:00 [INFO] ENTRY_DECISION symbol=BTCUSDT mode=OU_ONLY bar=2026-10-21 10:00:00+00:00 signal=False reason=SESSION_CLOSED\n",
        encoding="utf-8",
    )

    # 1 legacy v1 trade (Oct 20, pre-macro archive, missing strategy_id/strategy_mode/macro_mode/entry_time/config_hash)
    # + 1 new schema v3 trade (Nov 12, post-macro archive, full attribution)
    perf_tracker = LivePerformanceTracker(rep_dir / "performance_tracker.json")
    perf_tracker.stats["history"].append({
        "symbol": "USDJPY",
        "tf": "M15",
        "side": "SHORT",
        "entry": 158.149,
        "exit": 158.099,
        "net_pnl": 0.03,
        "gross_r": 0.36,
        "net_r": 0.22,
        "exit_reason": "time_stop",
        "time": "2026-10-20 12:00:00+00:00",
        "schema_version": 1,
    })
    perf_tracker.stats["total_trades"] = 1
    perf_tracker.stats["tp_count"] = 1
    perf_tracker.save()

    ident_v3 = build_strategy_identity(
        symbol="NAS100", timeframe="M15", strategy_mode="OU_ONLY", macro_mode="External_Begonya_Macro", source="MT5"
    )
    perf_tracker.record_closed_trade({
        "strategy_id": ident_v3.strategy_id,
        "source": "MT5",
        "symbol": "NAS100",
        "timeframe": "M15",
        "strategy_mode": "OU_ONLY",
        "macro_mode": "External_Begonya_Macro",
        "config_hash": ident_v3.config_hash,
        "side": "LONG",
        "signal_time": "2026-11-12 14:00:00+00:00",
        "entry_time": "2026-11-12 14:15:00+00:00",
        "exit_time": "2026-11-12 15:00:00+00:00",
        "entry": 20500.0,
        "exit": 20650.0,
        "gross_r": 1.50,
        "net_r": 1.46,
        "net_pnl": 146.0,
        "exit_reason": "tp2",
        "units": 1.0,
        "cost_price": 4.0,
    })

    rec = BenchmarkRecorder(
        benchmark_dir=bm_dir,
        reports_dir=rep_dir,
        macro_gate_path=tmp_path / "non_existent_gate.json",
    )
    payload = rec.sync()

    assert payload["execution_environment"] == "OHLC_PAPER_SIMULATION_NOT_BROKER_FILLS"
    assert payload["actual_broker_fills_included"] is False

    # Counterfactual honesty check: unverified rejections are NOT counted as verified correct rejections!
    assert payload["summary"]["verified_counterfactual_correct_rejections_count"] == 0
    assert payload["summary"]["unverified_filter_rejections_sample_count"] == 1

    # Check watcher.log backfill did NOT fabricate timeframe or macro_mode
    unv_rej = payload["categories"]["unverified_filter_rejections"][0]
    assert unv_rej["symbol"] == "BTCUSDT"
    assert unv_rej["timeframe"] is None
    assert unv_rej["macro_mode"] is None
    assert unv_rej["macro_context"]["status"] == "NO_DATA"

    # Check legacy v1 trade vs schema v3 trade attribution
    audit = payload["historical_attribution_audit"]
    assert audit["fully_attributed_schema_v3_trades"] == 1
    assert audit["legacy_incomplete_trades"] == 1
    assert audit["causal_macro_matched_trades"] == 1
    assert audit["no_data_or_pre_archive_macro_trades"] == 1

    succ = payload["categories"]["successful_entries"]
    t_legacy = succ[0]
    assert t_legacy["strategy_id"] is None
    assert t_legacy["strategy_mode"] is None
    assert t_legacy["macro_mode"] is None
    assert t_legacy["config_hash"] is None
    assert t_legacy["entry_time"] is None
    assert t_legacy["macro_context"]["status"] == "NO_DATA"
    assert t_legacy["macro_context"]["causal_check_passed"] is False

    t_v3 = succ[1]
    assert t_v3["strategy_id"] == ident_v3.strategy_id
    assert t_v3["config_hash"] == ident_v3.config_hash
    assert t_v3["execution_model"] == "OHLC_PAPER_SIMULATION"
    assert t_v3["actual_broker_fill"] is False
    assert t_v3["macro_context"]["status"] == "CAUSAL_EXTERNAL_OK"
    assert t_v3["macro_context"]["gate_direction"] == "LONG_ONLY"

    # Markdown report honesty verification
    md = generate_markdown_report(payload, macro_history_count=1)
    assert "OHLC_PAPER_SIMULATION" in md
    assert "Karşı-Olgusal Doğrulanmış Doğru Redler" in md

    # Telegram open/close message framing verification
    open_msg = format_trade_open_message({"symbol": "NAS100", "timeframe": "M15", "side": "LONG", "strategy_id": ident_v3.strategy_id})
    close_msg = format_trade_close_message(t_v3, perf_tracker.get_stats())
    assert "OHLC_PAPER_SIMULATION" in open_msg
    assert "OHLC_PAPER_SIMULATION" in close_msg
