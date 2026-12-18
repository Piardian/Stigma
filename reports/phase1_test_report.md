# Stigma Phase 1 — Test & Verification Report

## 1. Test Execution Summary

- **Command Executed:** `python -m pytest -v`
- **Working Directory:** `C:\Users\piard\Documents\antigravity\calm-mendeleev\stigma-phase1`
- **Python / Pytest Environment:** Python `3.12.10`, `pytest-9.2.0` on Windows (`win32`)
- **Total Tests Executed:** **78**
- **Passed:** **78**
- **Failed:** **0**
- **Skipped / XFailed:** **0**
- **Execution Time:** `12.07s`

---

## 2. Phase 1 New Verification Tests (`tests/test_phase1_integrity.py` — 12/12 PASSED)

| Test Function | Category Verified | Result | What Was Proven |
|---|---|---|---|
| `test_strategy_identity_uniqueness_across_all_dimensions` | A. Strategy Identity | **PASS** | Distinct symbol, timeframe (`M15` vs `H1`), `strategy_mode`, `macro_mode` (`Autonomous` vs `EMA200_Direction` vs `External_Begonya_Macro`), `source`, `model_version`, and `config_hash` produce collision-free 6-part canonical IDs. |
| `test_deduplicator_and_tracker_isolation_no_cross_blocking` | A. Tracker Isolation | **PASS** | Concurrent strategies on `NAS100` (`OU_ONLY`) across different macro modes and timeframes maintain independent deduplication state, bar cursors, active/pending positions, and SL cooldown timers. |
| `test_legacy_non_canonical_tracker_keys_quarantined_non_destructively` | A. Legacy Quarantine | **PASS** | Pre-Phase-1 2-part keys (`NAS100:OU_ONLY`) in positions, cursors, and cooldowns are moved to `live_positions.quarantine.json` without blocking canonical strategies or losing historical state. |
| `test_scanner_runs_multiple_strategies_same_symbol_mode_independently` | A. End-to-End Scanner Isolation | **PASS** | `scan_whitelisted_strategies` evaluates `NAS100 M15 OU Autonomous` and `NAS100 M15 OU EMA200_Direction` in the same scan pass and queues 2 distinct positions without collision. |
| `test_timeframe_propagation_m15_vs_h1_through_decision_and_trigger` | B. Timeframe Propagation | **PASS** | `dynamic_time_stop(10.0, "M15") == 30` vs `dynamic_time_stop(10.0, "H1") == 20`; invalid timeframes (`H4`) and mismatched `(timeframe="M15", timeframe_minutes=60)` raise `ValueError` (zero silent fallback). |
| `test_evaluate_feature_window_propagates_m15_from_timeframe_minutes` | B. Decision & Backtest Propagation | **PASS** | Regression spy proves `evaluate_closed_bar(..., timeframe_minutes=15)` passes `timeframe="M15"` into `evaluate_stigma_trigger`, and `backtest` preserves `M15` vs `H1` metadata. |
| `test_macro_causality_blocks_future_snapshots_and_marks_no_data` | C. Macro Causality | **PASS** | `CausalMacroTimeline` rejects un-timestamped entries, blocks future snapshots (`2026-11-09` snapshot queried at `2026-10-20` returns `NO_DATA`, `bias=0`, `causal_check_passed=False`), allows exact boundary `macro_ts == decision_ts`, and marks unlisted symbols `UNKNOWN`. |
| `test_ema200_direction_separated_from_external_begonya_macro` | C. Macro Source Separation | **PASS** | `EMA200_Direction` resolves as `INTERNAL_EMA200` while `External_Begonya_Macro` without external timeline resolves as `NO_DATA` (`bias=0`) without silently substituting EMA200. |
| `test_walk_forward_selection_blocks_oos_and_full_leakage` | D. Walk-Forward Leakage Protection | **PASS** | Passing `_forbidden_oos` raises `WALK_FORWARD_LEAKAGE_VIOLATION`; negative in-sample (`USDJPY M15 MOM` Phase 5 reproduction) is `REJECTED` even with `+9999` OOS PnL; mutating OOS prices leaves `evaluate_wf_split` `selection_verdict` identical. |
| `test_whitelist_and_discovery_separation_blocks_unapproved_from_scanner` | E. Whitelist & Discovery Separation | **PASS** | Legacy 0-trade `"WHITELISTED"` universe expansion entries are caught as `DISCOVERY_CANDIDATE` and blocked alongside `HISTORICAL_REJECTED`; `build_separated_registry` preserves `REJECTED` and `INCONCLUSIVE` history with `confirmed_positive_edge="NONE"`. |
| `test_configuration_single_source_of_truth_and_hash_sensitivity` | F. Config Consistency | **PASS** | `configs/research.json` governs `estimate_ou_half_life` and `calculate_hurst_vr`; modifying thresholds alters `config_hash` and signal validity; legacy drifted list config and `live_execution_enabled=True` fail validation. |
| `test_benchmark_attribution_schema_v3_and_legacy_honesty` | G. Benchmark Attribution | **PASS** | Schema v3 trades store full attribution; legacy v1 trades keep unknown fields as `None` and pre-archive macro as `NO_DATA`; `watcher.log` backfill does not guess `timeframe` or `macro_mode`; unverified filter rejections are separated (`verified_counterfactual_correct_rejections_count == 0`); reports declare `OHLC_PAPER_SIMULATION`. |

---

## 3. Baseline Regression & Parity Suite (`tests/test_stigma_quant.py` — 66/66 PASSED)

All 66 existing tests in `tests/test_stigma_quant.py` were executed and passed (`0` failures), including:
- 4 entry-bar intrabar SL/TP conflict resolution tests (`test_entry_bar_stop_and_target_evaluated_on_entry_candle`)
- 18 end-to-end scanner ↔ pending fill ↔ persisted tracker ↔ backtest bit-exact parity tests (`test_scanner_paper_and_backtest_end_to_end_parity`)
- Closed-bar SHA-256 future-independence and 350-bar catch-up window preservation tests
- Hurst, Lo-MacKinlay VR, Adaptive Kalman Filter, Yang-Zhang Volatility, and OU Half-Life mathematical tests
- Net R:R gate, Cost-to-SL armor, Session/Weekend rules, 3-stage Runner lifecycle, Currency Exposure cap, and 4-bar persisted SL cooldown parity tests.
