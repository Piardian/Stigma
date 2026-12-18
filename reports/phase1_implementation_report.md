# Stigma Phase 1 — Implementation Report

## 1. Execution Summary

- **Worktree Path:** `C:\Users\piard\Documents\antigravity\calm-mendeleev\stigma-phase1`
- **Branch:** `phase1/research-integrity-isolation`
- **Base Commit:** `ededc63870f0ee03e6c2210673384d178079c1b1`
- **Active Config Hash (SHA-256):** `2b3791315279c255985030a6ccc1dca090dc0c5e496972a4ed3d10c29c80ae6c` (`stigma-phase1-v1@2b3791315279`)
- **Parameter Optimization Performed:** **NONE** (strictly preserved active econometric thresholds while unifying configuration and eliminating integrity defects).

---

## 2. Implemented Changes by File

### New Modules & Test Suites Created
1. `stigma/config.py`:
   - Implemented `load_research_config`, `validate_research_config`, `canonical_config_json`, and `compute_config_hash`.
   - Enforces `live_execution_enabled is False` and rejects legacy drifted list formats (`"random_walk_veto": [0.46, 0.54]`).
2. `stigma/strategy_identity.py`:
   - Implemented `StrategyIdentity`, `build_strategy_identity`, `strategy_identity_from_mapping`, `is_canonical_strategy_id`, `normalize_timeframe`, and `normalize_macro_mode`.
   - Canonical 6-part unique identity: `{SOURCE}:{SYMBOL}:{TIMEFRAME}:{STRATEGY_MODE}:{MACRO_MODE}:{MODEL_VERSION}@{SHORT_CONFIG_HASH}`.
3. `stigma/walk_forward.py`:
   - Implemented `select_walk_forward_candidate` (strictly Train + Validation only; raises `WALK_FORWARD_LEAKAGE_VIOLATION` if OOS or Full metrics are passed).
   - Implemented `audit_locked_oos` (post-selection OOS diagnostic with `HISTORICAL_OOS_CONTAMINATED`, `MULTIPLE_TESTING_SELECTION_BIAS`, and `LOW_STATISTICAL_POWER` warnings; `confirmed_positive_edge=False`).
   - Implemented `classify_strategy_record_status` and `load_and_filter_strategy_registry` separating `FORWARD_CANDIDATE`, `HISTORICAL_WHITELIST_LEAKED_OOS`, `DISCOVERY_CANDIDATE`, `HISTORICAL_REJECTED`, and `HISTORICAL_INCONCLUSIVE`.
4. `tests/test_phase1_integrity.py`:
   - Added 12 comprehensive multi-assertion unit and integration tests covering all 7 mandatory Phase 1 defect categories.

### Modified Existing Files
1. `configs/research.json`:
   - Synchronized with active econometric and walk-forward rules (`schema_version: 1.1.0`, `model_version: stigma-phase1-v1`) as the single source of truth read directly by the engine.
2. `stigma/quant_engine.py`:
   - Connected `calculate_hurst_vr`, `estimate_ou_half_life`, `dynamic_time_stop`, and `evaluate_stigma_trigger` directly to `load_research_config()`.
   - Removed silent fallback to H1 in `dynamic_time_stop`: invalid/unknown timeframes now raise `ValueError` via `normalize_timeframe`.
   - Attached `timeframe` and `config_hash` to emitted signal payloads.
3. `stigma/decision.py`:
   - Fixed M15/H1 propagation bug: `evaluate_feature_window` normalizes `timeframe` and `timeframe_minutes` via `normalize_timeframe` and passes `timeframe=tf_norm` to `evaluate_stigma_trigger`.
   - Integrated causal macro resolution (`_resolve_macro_for_bar`) supporting `Autonomous`, `EMA200_Direction`, and `External_Begonya_Macro` evaluated at closed-bar decision timestamp (`bar_open + timeframe_minutes`).
   - Attached `config_hash`, `timeframe`, `timeframe_minutes`, and `macro_resolution` to every decision output.
4. `stigma/macro_gate.py`:
   - Replaced static single-scalar reader with `CausalMacroTimeline` and `resolve_causal_macro`.
   - Enforced `macro_timestamp <= decision_timestamp`; rejected un-timestamped snapshots; blocked future snapshots from leaking into historical bars; explicitly emitted `NO_DATA` or `UNKNOWN` (with `bias=0` and `causal_check_passed=False`) when external data is unavailable.
   - Explicitly separated `EMA200_Direction` (`INTERNAL_EMA200`) from `External_Begonya_Macro` (`EXTERNAL_SNAPSHOT`).
5. `stigma/backtest_engine.py`:
   - Propagated `timeframe`, `timeframe_minutes`, `macro_mode`, `external_macro_timeline`, `symbol`, `source`, and `config_hash` across `backtest(...)`.
   - Stamped every simulated trade with `strategy_id`, `symbol`, `timeframe`, `strategy_mode`, `macro_mode`, `config_hash`, and `execution_model="OHLC_BAR_SIMULATION"`.
   - Updated deprecated `Timestamp.dayofweek` to `Timestamp.day_of_week` (eliminating 388 Pandas deprecation warnings).
6. `stigma/execution_notifier.py`:
   - Upgraded `SignalDeduplicator`, `LivePositionTracker`, cursors, and SL cooldowns to key by canonical 6-part `strategy_id`.
   - Implemented non-destructive legacy quarantine (`live_positions.quarantine.json`): quarantined 66 legacy 2-part cursors and 13 legacy 2-part SL cooldowns on load without data loss.
   - Upgraded `LivePerformanceTracker.record_closed_trade` to Schema v3 with `by_strategy` sub-ledgers, `strategy_id`, `config_hash`, and `execution_model="OHLC_PAPER_SIMULATION"`.
   - Updated Telegram message formatters to display `strategy_id` and explicitly state `OHLC_PAPER_SIMULATION (Gercek Broker Dolumu Degildir)`.
7. `run_pipeline.py`:
   - Updated `scan_whitelisted_strategies` to filter runnable strategies through `load_and_filter_strategy_registry` (blocking `DISCOVERY_CANDIDATE`, `HISTORICAL_REJECTED`, and `HISTORICAL_INCONCLUSIVE` by default), isolate trackers/dedup/cursors by `StrategyIdentity`, propagate `timeframe` and `CausalMacroTimeline`, and report true runnable strategy counts instead of hardcoded `"6"`.
   - Updated `run_walk_forward` to include leak-free `selection_verdict` and `oos_audit`.
8. `run_matrix.py`:
   - Removed leaked `res_full` and OOS-based selection rules from `evaluate_wf_split` and `run_all_matrices`.
   - Separated `MACRO_MODES = ["Autonomous", "EMA200_Direction", "External_Begonya_Macro"]`.
   - Output registry now separates `forward_candidates`, `historical_rejected_strategies`, and `historical_inconclusive_strategies` with `confirmed_positive_edge_count: 0`.
9. `stigma/benchmark_recorder.py` & `benchmark_reporter.py`:
   - Eliminated future macro snapshot leakage in `_resolve_macro_for_event` using `CausalMacroTimeline` (65 pre-archive historical trades now honestly carry `status: "NO_DATA"` instead of future Nov 9 snapshots).
   - Stopped fabricating `timeframe` and `macro_mode` during `watcher.log` backfill.
   - Preserved unknown legacy v1/v2 trade fields as `null` (`None`) and added `historical_attribution_audit`.
   - Reclassified unverified filter vetoes as `UNVERIFIED_FILTER_REJECTION` (`verified_counterfactual_correct_rejections_count: 0`) and labeled reports as `OHLC_PAPER_SIMULATION_NOT_BROKER_FILLS`.
10. `scripts/build_full_universe.py`, `scripts/generate_expanded_whitelist.py`, `scripts/audit_performance.py`, `stigma/__init__.py`:
    - Rebuilt registry generation so discovery specs are stored as `DISCOVERY_CANDIDATE` (52 entries), historical matrix failures remain `HISTORICAL_REJECTED` (38) and `HISTORICAL_INCONCLUSIVE` (12), historical OOS-selected entries are quarantined as `HISTORICAL_WHITELIST_LEAKED_OOS` (6), and Phase 2 research targets are isolated as `FORWARD_CANDIDATE` (8), with `confirmed_positive_edge: "NONE"`.
