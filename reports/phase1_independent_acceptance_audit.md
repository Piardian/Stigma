# Stigma Phase 1 — Independent Acceptance Audit Report

- **Audit Timestamp (UTC):** `2026-12-09T08:40:00Z`
- **Audited Worktree:** `C:/Users/piard/Documents/antigravity/calm-mendeleev/stigma-phase1`
- **Audited Branch:** `phase1/research-integrity-isolation`
- **Base Commit Verified:** `ededc63870f0ee03e6c2210673384d178079c1b1`
- **Main Repository (`C:/Users/piard/Desktop/StigmaProject`):** Verified untouched (`main` at `ededc63870f0ee03e6c2210673384d178079c1b1`, exact pre-existing 7 modified code files `365 insertions / 163 deletions` preserved).
- **Audit Constraint Compliance:** Read-only code audit performed on `stigma-phase1` (no source code modified, no commits/merges/deploys, no live broker/MT5/Binance/Telegram/Task Scheduler calls). Independent `pytest` verification run in isolated test environment.

---

## 1. Executive Summary of Claim Classifications

| # | Audit Domain / Claim | Verdict | Severity of Gaps Found | Primary Evidence (`file:function:lines`) |
|---|---|---|---|---|
| 1 | Git Baseline & Main Repo Isolation | **`VERIFIED`** | None | `git rev-parse HEAD`, `git diff --stat` on `StigmaProject` vs `stigma-phase1` |
| 2 | Accuracy of the 5 Phase 1 Reports vs. Source Code | **`PARTIALLY_VERIFIED`** | Low (Summary vs. deduplicated count nuance) | `reports/phase1_*.md` vs `scripts/build_full_universe.py:121-251` & `stigma/walk_forward.py:387-433` |
| 3 | Strategy Identity & Tracker/Cursor/Cooldown/Dedup Isolation | **`PARTIALLY_VERIFIED`** | Medium (2-arg legacy helper & global currency cap) | `stigma/strategy_identity.py:99-232`, `stigma/execution_notifier.py:147-275, 765-1211`, `run_pipeline.py:244-422` |
| 4 | M15 / H1 Timeframe Propagation Across Real Call Chain | **`VERIFIED`** | None (minor note on zero-arg backwards-compat defaults) | `stigma/quant_engine.py:341-361, 393, 455`, `stigma/decision.py:108-114, 222`, `stigma/backtest_engine.py:143-149, 220-251`, `run_pipeline.py:239-240, 326, 353` |
| 5 | Macro Snapshot Timestamp Causality (`macro_ts <= decision_ts`) | **`PARTIALLY_VERIFIED`** | Medium (Naive local TRT timestamps in single-file JSON mode) | `stigma/macro_gate.py:47-65, 116-138, 180-355`, `stigma/benchmark_recorder.py:302-360` |
| 6 | Walk-Forward OOS & Full Leakage Prevention in Real Flows | **`VERIFIED`** | None | `stigma/walk_forward.py:107-278`, `run_matrix.py:109-203, 290-364`, `run_pipeline.py:64-159` |
| 7 | Whitelist, Discovery & Forward Candidate Separation in Scanner | **`PARTIALLY_VERIFIED`** | Medium (`HISTORICAL_WHITELIST_LEAKED_OOS` allowed by default; bare-dict fallback) | `stigma/walk_forward.py:59-63, 281-433`, `run_pipeline.py:187-190, 712-716` |
| 8 | Configuration Single Source of Truth & `config_hash` Binding | **`PARTIALLY_VERIFIED`** | Medium (6 secondary parameters still hardcoded/env-read outside `cfg`) | `configs/research.json:1-115`, `stigma/config.py:21-216`, `stigma/position_engine.py:99, 108-109`, `stigma/execution_notifier.py:1011, 1035, 1198` |
| 9 | Benchmark Schema v3 Attribution & Counterfactual Honesty | **`VERIFIED`** | Low (1 test-run side-effect snapshot appended to worktree JSONL) | `stigma/execution_notifier.py:609-729`, `stigma/benchmark_recorder.py:198-280, 385-569`, `benchmark_reporter.py:18-137` |
| 10 | Legacy Quarantine & Historical Record Migration Safety | **`VERIFIED`** | None | `stigma/execution_notifier.py:818-865, 920-971`, `reports/live_positions.quarantine.json:1-89` |
| 11 | Independent Execution & Quality Audit of 78 Tests | **`PARTIALLY_VERIFIED`** | Low-Medium (Scanner test mocks `evaluate_live_entry`; no test for naive TRT single-file macro) | `tests/test_phase1_integrity.py:1-696`, `tests/test_stigma_quant.py:1-1315` (`78 passed in 13.90s`) |
| 12 | Enumeration & Hypothesis Mapping of the 8 `FORWARD_CANDIDATE`s | **`VERIFIED`** | Low (Macro expansion asymmetry: 3 modes for Priority 1 vs 1 mode for BTCUSDT) | `reports/whitelist.json:7-184`, `scripts/build_full_universe.py:127-138` |

---

## 2. Detailed Task-by-Task Audit Findings & Code Evidence

### Task 1: Git Baseline vs. Worktree Comparison & Main Repository Isolation
- **Classification:** **`VERIFIED`**
- **Evidence:**
  - `C:/Users/piard/Desktop/StigmaProject`: Branch `main`, HEAD `ededc63870f0ee03e6c2210673384d178079c1b1`. Diff stat across `run_pipeline.py` and `stigma/` shows `7 files changed, 365 insertions(+), 163 deletions(-)` — identical to the user's pre-Phase-1 uncommitted changes. Zero untracked Phase 1 files were leaked into `StigmaProject`.
  - `C:/Users/piard/Documents/antigravity/calm-mendeleev/stigma-phase1`: Branch `phase1/research-integrity-isolation`, HEAD `ededc63870f0ee03e6c2210673384d178079c1b1`. Contains 18 modified tracked files (`3,302 insertions / 1,479 deletions`) plus 3 new `stigma/` modules (`config.py`, `strategy_identity.py`, `walk_forward.py`), 1 new test file (`tests/test_phase1_integrity.py`), and 5 `reports/phase1_*.md` files.

---

### Task 2: Audit of the Five Phase 1 Reports Against Source Code
- **Classification:** **`PARTIALLY_VERIFIED`**
- **Verified Claims:**
  - `reports/phase1_baseline_report.md`, `phase1_implementation_report.md`, `phase1_test_report.md`, `phase1_research_integrity_checklist.md`, and `phase1_remaining_risks.md` all exist, accurately cite the baseline commit `ededc63870f0ee03e6c2210673384d178079c1b1` and config hash `2b3791315279c255985030a6ccc1dca090dc0c5e496972a4ed3d10c29c80ae6c`, and explicitly conclude `CONFIRMED_POSITIVE_EDGE: NONE`.
- **Discrepancies Found (Severity: LOW):**
  1. **Raw Section Counts vs. Deduplicated Registry Counts:** `phase1_implementation_report.md` (line 66) and `phase1_research_integrity_checklist.md` (line 11) report the raw section counts written by `scripts/build_full_universe.py:240-250` (`8` `FORWARD_CANDIDATE`, `6` `HISTORICAL_WHITELIST_LEAKED_OOS`, `52` `DISCOVERY_CANDIDATE`, `38` `HISTORICAL_REJECTED`, `12` `HISTORICAL_INCONCLUSIVE` = `116` total records). However, 6 of the `FORWARD_CANDIDATE` strategies (specifically the `Autonomous` and `EMA200_Direction` variants of `NAS100 M15 OU`, `USDJPY H1 OU`, `BTCUSDT H1 OU`, and `USDJPY M15 MOM`) share the exact same `strategy_id` as entries in `historical_whitelisted_strategies` (5 entries) and `historical_rejected_strategies` (`USDJPY_H1_OU_ONLY_Autonomous`, 1 entry). When `load_and_filter_strategy_registry` (`stigma/walk_forward.py:374-422`) loads `reports/whitelist.json`, it iterates `forward_candidates` first and deduplicates by `seen_ids`, resulting in **110 unique strategies** and **9 runnable strategies** (`8` `FORWARD_CANDIDATE` + `1` remaining `HISTORICAL_WHITELIST_LEAKED_OOS`, namely `USDJPY_M15_MOM_ONLY_EMA200_Direction`). This side-effect was not explained in the implementation report.

---

### Task 3: Strategy Identity Consistency Across Scanner, Tracker, Cursor, Cooldown & Position State
- **Classification:** **`PARTIALLY_VERIFIED`**
- **Verified Code Paths:**
  - **Canonical Format:** `stigma/strategy_identity.py:99-123` (`StrategyIdentity.strategy_id`) produces `{SOURCE}:{SYMBOL}:{TIMEFRAME}:{STRATEGY_MODE}:{MACRO_MODE}:{MODEL_VERSION}@{SHORT_CONFIG_HASH}` (6 colon-separated tokens), validated by `is_canonical_strategy_id` (`lines 216-232`).
  - **Scanner Call Chain (`run_pipeline.py`):**
    - Constructs `ident = strategy_identity_from_mapping(st, ...)` (`lines 244-250`).
    - Keying `last_times[strat_id]` (`line 268`).
    - Cursor read/write: `position_tracker.last_evaluated(ident)` (`line 273`) and `position_tracker.mark_evaluated(ident, t)` (`lines 400, 408, 421`).
    - Position lookup/update/queue: `has_position(ident)` (`line 309`), `get_position(ident)` (`lines 274, 311`), `update_candle(ident, candle, ...)` (`lines 331-337`), `queue_position(payload, ...)` (`line 417`).
    - Signal deduplication: `deduplicator.should_emit(ident, str(t))` (`line 391`) -> keys by `f"{strat_id}|{t_str}"` (`stigma/execution_notifier.py:237`).
    - SL Cooldown check & write: `position_tracker.check_sl_cooldown(ident, t)` (`line 394`) and `self.cooldowns[key] = until_dt.isoformat()` (`stigma/execution_notifier.py:1206`).
    - Performance history & sub-ledger: `LivePerformanceTracker.record_closed_trade` (`stigma/execution_notifier.py:651-726`) records `strategy_id` and updates `stats["by_strategy"][strat_id]`.
- **Issues / Risks Found (Severity: MEDIUM):**
  1. **Legacy 2-Arg Compatibility Helper `_find_matching_legacy_call_key` (`stigma/execution_notifier.py:1055-1069` & `resolve_tracker_identity_key:164-195`):** To keep old unit tests passing (`has_position("BTCUSDT", "MOM_ONLY")`), 2-argument string calls without `timeframe`/`macro_mode` default to `source="LOCAL", timeframe="M15", macro_mode="Autonomous"`, and if not found, scan `self.active_positions` for a single matching `(symbol, strategy_mode)`. While `run_pipeline.py` and `backtest_engine.py` always pass full `StrategyIdentity` / canonical dicts, any external caller using the 2-arg legacy signature when 1 position is open on `H1` would match that `H1` position, and when 2 positions are open (`M15` and `H1`) would silently miss `H1` and check `LOCAL:SYM:M15:...`.
  2. **Portfolio-Wide Currency Exposure Gate (`run_pipeline.py:402`, `stigma/execution_notifier.py:1028-1053`):** `position_tracker.check_currency_limit(sym, payload["side"])` counts directional currency legs across **all** `self.active_positions.values()` regardless of `strategy_id` (default cap `2` unprotected trades per currency direction). Thus, if two `FORWARD_CANDIDATE` variants on `USDJPY` (e.g., `USDJPY H1 OU Autonomous` and `USDJPY H1 OU EMA200_Direction`) both open `LONG` positions simultaneously in the shared paper scanner, they consume 2 `USD:LONG` and 2 `JPY:SHORT` slots and will block a third `USD:LONG` or `JPY:SHORT` strategy (such as `USDJPY H1 OU External_Begonya_Macro` or `EURUSD SHORT`). While intentional as a portfolio risk rule, in a multi-variant *research* paper scanner it creates cross-strategy signal censoring unless each research cohort runs with its own tracker file or `MAX_SAME_CURRENCY_EXPOSURE=0`.

---

### Task 4: M15 / H1 Timeframe Propagation Across Real Call Chains
- **Classification:** **`VERIFIED`**
- **Evidence Across Call Chains:**
  1. **Scanner Chain:** `run_pipeline.py:239-240` (`tf = normalize_timeframe(...)`, `minutes = VALID_TIMEFRAMES[tf]`) -> `evaluate_live_entry(..., timeframe=tf, timeframe_minutes=minutes)` (`lines 326-327, 353-354`) -> `stigma/decision.py:evaluate_closed_bar` (`line 238`) -> `evaluate_feature_window` (`lines 112-113`: `tf_norm = normalize_timeframe(timeframe=timeframe, timeframe_minutes=timeframe_minutes)`) -> `stigma/quant_engine.py:evaluate_stigma_trigger(..., timeframe=tf_norm)` (`decision.py:222`) -> `dynamic_time_stop(half_life, timeframe=tf_norm, config=cfg)` (`quant_engine.py:455`).
  2. **Backtest & Walk-Forward Matrix Chain:** `run_matrix.py:254-255, 297-298` -> `evaluate_wf_split(..., timeframe=tf, tf_min=tf_min)` (`lines 133-134, 154-155`) -> `stigma/backtest_engine.py:backtest(..., timeframe=tf_norm, timeframe_minutes=eff_tf_min)` (`lines 147-148, 220-221, 250-251`) -> `evaluate_closed_bar` -> `evaluate_feature_window` -> `evaluate_stigma_trigger` -> `dynamic_time_stop`.
  3. **Anti-Silent-Fallback Verification:** `stigma/strategy_identity.py:41-68` (`normalize_timeframe`) raises `ValueError` on unknown timeframe codes (e.g. `"H4"`), invalid minutes, or contradictions (`timeframe="M15", timeframe_minutes=60`). `stigma/quant_engine.py:352` calls `normalize_timeframe` at entry to `dynamic_time_stop`.
  4. **Minor Note (Severity: LOW):** `evaluate_feature_window` (`stigma/decision.py:108-110`) retains `tf_norm = "H1"` *only* when **both** `timeframe is None and timeframe_minutes is None`, and `backtest` (`stigma/backtest_engine.py:143-145`) infers bar frequency from `df.index` median delta when neither argument is supplied. All production callers (`run_pipeline.py`, `run_matrix.py`) pass both explicitly.

---

### Task 5: Macro Snapshot Timestamp Causality & Look-Ahead Prevention
- **Classification:** **`PARTIALLY_VERIFIED`**
- **Verified Protections:**
  - **Separation of EMA200 vs. External Macro:** `stigma/macro_gate.py:357-445` (`resolve_causal_macro`) cleanly separates `Autonomous` (`bias=0`, `NONE`), `EMA200_Direction` (`INTERNAL_EMA200`, `1 if close > ema_200 else -1`), and `External_Begonya_Macro` (`CausalMacroTimeline`).
  - **Decision Timestamp Alignment:** `stigma/decision.py:138-143` computes `decision_close_ts = decision_bar_ts + pd.Timedelta(minutes=tf_min)` (the causal bar-close instant) before querying `_resolve_macro_for_bar`.
  - **Future Snapshot Blocking in JSONL History:** `CausalMacroTimeline.from_jsonl` (`stigma/macro_gate.py:152-178`) sorts snapshots ascending, discards any entry lacking a parseable timestamp (preventing `ts=0.0` poisoning), and `resolve` (`lines 244-270`) iterates `if snap_ts <= dec_ts: chosen = ... else: break`. When all snapshots are in the future (`chosen is None`), it returns `status="NO_DATA", bias=0, causal_check_passed=False`.
  - **Verification on Real `macro_gate_history.jsonl`:** Independent probe confirmed `extract_snapshot_timestamp` (`stigma/macro_gate.py:119-127`) prioritizes `wrapper["recorded_at"]` (which is UTC ISO-8601, e.g., `2026-11-09T17:35:32.479824+00:00`) over `payload["timestamp"]` (`"2026-11-09 20:05:14"`, which is local TRT `UTC+3` without a timezone suffix!). Because `wrapper["recorded_at"]` is checked first in JSONL files, all 253 JSONL snapshots were parsed at their true UTC epoch instants, and all 65 pre-Nov-9 historical trades in `benchmark/benchmark_records.json` were accurately marked `NO_DATA`.
- **Defect Found (Severity: MEDIUM):**
  1. **Naive Local Timezone Assumption in Single-File Macro Mode (`stigma/macro_gate.py:47-64` & `180-198`):** In real Begonya payloads (verified in `benchmark/macro_gate_history.jsonl` line 1 and line 253), `payload["timestamp"]` is written as a **timezone-naive local TRT (`UTC+3`) string** (e.g., `"2026-11-09 20:05:14"` when UTC was `17:35:32+00:00`, and `"2026-12-09 11:04:35"` when UTC was `08:30:09+00:00`). In `parse_utc_timestamp` (`stigma/macro_gate.py:58-59`), any naive timestamp (`dt.tzinfo is None`) is coerced via `dt.replace(tzinfo=timezone.utc)` — treating `UTC+3` wall time as `UTC` (+3 hours shifted into the future!).
     - *Impact on JSONL mode (`scan_whitelisted_strategies`, `run_matrix.py`, `BenchmarkRecorder`):* **None**, because `wrapper["recorded_at"]` has `+00:00` and takes precedence (`lines 124-125`).
     - *Impact on CLI single-file mode (`run_pipeline.py --macro-file gate.json`, `CausalMacroTimeline.from_single_file`):* There is no JSONL `wrapper`, so `extract_snapshot_timestamp(payload)` reads `payload["timestamp"]` (`"11:04:35"`), labels it `11:04:35+00:00` (3 hours in the future relative to true UTC `08:04:35+00:00`), which causes `snap_ts <= dec_ts` to fail (`NO_DATA`) for 3 hours of real-time bars, or misaligns historical single-file timestamps by 3 hours. Naive timestamps from external files should either be rejected (`ValueError` / `UNKNOWN`) or require explicit timezone offsets.
  2. **Legacy Unanchored Fallback in `load_macro_bias` (`stigma/macro_gate.py:520-540`):** When `load_macro_bias(path, autonomous=False)` is called with `decision_time=None` on a single scalar JSON file, it still returns `bias` (`-1/0/+1`) with `causal_check_passed=False` for backward compatibility with `test_macro_gate_fail_closed`. No production pipeline calls `load_macro_bias` anymore (`run_pipeline.py:737-745` uses `CausalMacroTimeline` instead), so `load_macro_bias` is dead in `run_pipeline.py` (imported at `line 47` but unused).

---

### Task 6: Walk-Forward Selection OOS & Full Leakage Prevention in Real Flows
- **Classification:** **`VERIFIED`**
- **Evidence:**
  1. **Selection Function (`stigma/walk_forward.py:107-206`):** `select_walk_forward_candidate` accepts only `train_metrics` and `val_metrics` (plus trap parameters `_forbidden_oos` / `_forbidden_full` that raise `ValueError("WALK_FORWARD_LEAKAGE_VIOLATION...")`). Selection requires `n_train >= min_train`, `n_val >= min_val`, `train_pnl > 0`, `train_pf >= 1.05`, `val_pnl > 0`, `val_pf >= 1.05`, and `val_dd < 0.20`.
  2. **Real Matrix Runner Flow (`run_matrix.py:109-203` & `290-364`):**
     - `res_full = backtest(df, ...)` has been **completely deleted** from `evaluate_wf_split`. Only `df_train` (60%), `df_val` (20%), and `df_oos` (20%) are backtested.
     - At `run_matrix.py:307`, the strategy's `lifecycle_status` and `status` come **exclusively** from `decision = wf_data["selection_verdict"]["selection_status"]`.
     - `audit_locked_oos` (`run_matrix.py:174-181`, `stigma/walk_forward.py:209-278`) runs strictly post-selection for diagnostic reporting, hardcodes `"confirmed_positive_edge": False` (`line 270`), and emits `NOT_ELIGIBLE_FAILED_TRAIN_VAL_SELECTION` whenever Train+Val did not pass.
  3. **Real CLI Walk-Forward Flow (`run_pipeline.py:64-159`):** `run_walk_forward` likewise uses `select_walk_forward_candidate(train_metrics=res_train, val_metrics=res_val, ...)` and `audit_locked_oos(...)`, with no `res_full` computation.

---

### Task 7: Whitelist, Discovery & Forward Candidate Separation in Scanner
- **Classification:** **`PARTIALLY_VERIFIED`**
- **Verified Protections:**
  - `scripts/build_full_universe.py:187-236` and `reports/whitelist.json` separate strategies into `forward_candidates` (8), `historical_whitelisted_strategies` (6), `discovery_candidates` (52), `historical_rejected_strategies` (38), and `historical_inconclusive_strategies` (12), with `"confirmed_positive_edge": "NONE"`.
  - `DISCOVERY_CANDIDATE`, `HISTORICAL_REJECTED`, `REJECTED`, `HISTORICAL_INCONCLUSIVE`, and `INCONCLUSIVE` are **excluded** from `DEFAULT_SCANNER_ALLOWED_STATUSES` (`stigma/walk_forward.py:59-63`).
  - Even on an unmigrated legacy `whitelist.json` v6.0 file, `classify_strategy_record_status` (`stigma/walk_forward.py:314-329`) catches 0-trade entries and `"full universe portfolio expansion"` notes and reclassifies them on-the-fly as `DISCOVERY_CANDIDATE`, blocking them from the scanner.
- **Issues Found (Severity: MEDIUM):**
  1. **`HISTORICAL_WHITELIST_LEAKED_OOS` Included in `DEFAULT_SCANNER_ALLOWED_STATUSES` (`stigma/walk_forward.py:59-63`):**
     ```python
     DEFAULT_SCANNER_ALLOWED_STATUSES = frozenset({
         "CONFIRMED_POSITIVE_EDGE",
         "FORWARD_CANDIDATE",
         "HISTORICAL_WHITELIST_LEAKED_OOS",
     })
     ```
     Independent execution of `load_and_filter_strategy_registry(Path("reports/whitelist.json"))` proved that **9 strategies** (not 8!) are currently runnable by default when running `python run_pipeline.py --scan-whitelist`: the **8** `FORWARD_CANDIDATE` strategies **plus 1** `HISTORICAL_WHITELIST_LEAKED_OOS` strategy (`MT5:USDJPY:M15:MOM_ONLY:EMA200_Direction:stigma-phase1-v1@2b3791315279`). Why? Because in `scripts/build_full_universe.py:136`, only `USDJPY M15 MOM_ONLY Autonomous` was added to `forward_candidates`, while `USDJPY_M15_MOM_ONLY_Begonya_Macro` from `walk_forward_matrix.json` was mapped to `USDJPY M15 MOM_ONLY EMA200_Direction` under `historical_whitelisted_strategies` (`status="HISTORICAL_WHITELIST_LEAKED_OOS"`). Because `HISTORICAL_WHITELIST_LEAKED_OOS` is in `DEFAULT_SCANNER_ALLOWED_STATUSES`, that leaked-OOS strategy (which had negative Train PnL `-4.82` and negative Val PnL `-4.46`!) is still scanned by default unless `--allow-status FORWARD_CANDIDATE` is passed explicitly.
  2. **Bare-Dictionary Fallback in `classify_strategy_record_status` (`stigma/walk_forward.py:334-335`):**
     `if not raw_status and not has_any_metrics_block: return "FORWARD_CANDIDATE"` was added so minimal unit-test dicts (`{'whitelisted_strategies': [dict(source='BINANCE', symbol='BTCUSDT', ...)]}` in `tests/test_stigma_quant.py:114`) pass the scanner filter. However, if a malformed JSON entry in a custom registry file omits both `status`/`lifecycle_status` and `*_metrics`, it defaults permissive (`FORWARD_CANDIDATE`) rather than fail-closed (`DISCOVERY_CANDIDATE`).

---

### Task 8: Configuration Consistency & `config_hash` Binding
- **Classification:** **`PARTIALLY_VERIFIED`**
- **Verified Bindings:**
  - `configs/research.json` and `DEFAULT_RESEARCH_CONFIG` (`stigma/config.py:21-95`) match 100%, producing deterministic SHA-256 `2b3791315279c255985030a6ccc1dca090dc0c5e496972a4ed3d10c29c80ae6c`.
  - `calculate_hurst_vr`, `estimate_ou_half_life`, `dynamic_time_stop`, `evaluate_stigma_trigger` (`stigma/quant_engine.py`), `evaluate_feature_window` (`stigma/decision.py`), `backtest` (`stigma/backtest_engine.py`), `run_walk_forward` / `scan_whitelisted_strategies` (`run_pipeline.py`), and `evaluate_wf_split` / `run_all_matrices` (`run_matrix.py`) all read thresholds from `cfg` and attach `config_hash` to outputs, trade records, and `StrategyIdentity`.
- **Config/Code Drift Remaining on Secondary Parameters (Severity: MEDIUM):**
  The following 6 parameters exist in `configs/research.json`, so changing them changes `config_hash`, **but the runtime functions still read hardcoded literals or environment variables instead of `cfg`**:
  1. `momentum.trail_atr_multiple` (`1.2` in `research.json:68`): `stigma/position_engine.py:99` hardcodes `1.2 * atr` (`advance_position` does not accept `config`).
  2. `risk.extend_hold_floating_r` (`0.50` in `research.json:79`) & `risk.extend_hold_multiplier` (`2` in `research.json:80`): `stigma/position_engine.py:108-109` hardcodes `floating_r >= 0.50` and `base_max_bars * 2`.
  3. `risk.sl_cooldown_bars` (`4` in `research.json:77`): `stigma/backtest_engine.py:159` reads it from `cfg`, **but** `LivePositionTracker` (`stigma/execution_notifier.py:1011, 1198`) reads `int(os.environ.get("SL_COOLDOWN_BARS", 4))` instead of `cfg["risk"]["sl_cooldown_bars"]`! (Potential backtest vs. paper tracker drift if `research.json` changes `sl_cooldown_bars`.)
  4. `risk.max_same_currency_exposure` (`2` in `research.json:78`): `LivePositionTracker.check_currency_limit` (`stigma/execution_notifier.py:1035`) reads `int(os.environ.get("MAX_SAME_CURRENCY_EXPOSURE", 2))` instead of `cfg["risk"]["max_same_currency_exposure"]` (and `backtest_engine.py` is single-asset so currency cap only applies in multi-asset scanner).
  5. Kalman / Feature rolling window constants (`Q = 0.0005 * R`, 60-bar spread std window in `quant_engine.py:178, 232`; `atr14`, `ema_200`, 50-bar YZ median in `backtest_engine.py:30, 55, 63`; momentum pullback Z-bounds `-1.0..0.25` in `quant_engine.py:522, 541`; FX heuristic `entry < 200.0 and cost_price < 0.1` in `quant_engine.py:462`) remain code constants not parameterized in `research.json`.

---

### Task 9: Benchmark Schema v3 Attribution & Execution Model Framing
- **Classification:** **`VERIFIED`**
- **Evidence:**
  - `LivePerformanceTracker.record_closed_trade` (`stigma/execution_notifier.py:692-726`) writes `"schema_version": 3` with `"strategy_id"`, `"symbol"`, `"timeframe"`, `"strategy_mode"`, `"macro_mode"`, `"macro_source_type"`, `"macro_status"`, `"macro_timestamp"`, `"model_version"`, `"config_hash"`, `"execution_model": "OHLC_PAPER_SIMULATION"`, `"actual_broker_fill": False`, `"signal_time"`, `"entry_time"`, `"exit_time"`, `"gross_r"`, `"net_r"`, and `"exit_reason"`.
  - `BenchmarkRecorder.sync` (`stigma/benchmark_recorder.py:460-545`) preserves all 172 historical v1/v2 trades in `benchmark/benchmark_records.json` with `"fully_attributed_schema_v3_trades": 0`, `"legacy_incomplete_trades": 172`, unknown fields set to `null` (verified at `benchmark/benchmark_records.json:79-90`), and pre-Nov-9 macro set to `"NO_DATA"` (`lines 104-117`).
  - `_backfill_from_watcher_log` (`stigma/benchmark_recorder.py:242-292`) sets `"timeframe": tf_logged` (`None` when absent) and `"macro_mode": macro_logged` (`None` when absent), eliminating the old `"H1" if sym == "BTCUSDT" else "M15"` and `"Begonya_Macro"` fabrication.
  - Unverified filter rejections are separated from counterfactual wins: `"verified_counterfactual_correct_rejections_count": 0` (`benchmark/benchmark_records.json:32`), `"execution_environment": "OHLC_PAPER_SIMULATION_NOT_BROKER_FILLS"` (`line 4`).
  - **Minor Worktree Artifact Observation (Severity: LOW):** During Phase 1 report generation, running `BenchmarkRecorder(macro_gate_path=Path('nonexistent_external_gate.json')).sync()` hit `snapshot_macro_gate()` (`stigma/benchmark_recorder.py:153`), which fell back to `self._discover_macro_gate()` when `self.macro_gate_path.exists()` was `False`! That read the host's external `Begonya/shared/macro_bias_gate.json` (read-only) and appended 1 snapshot line (line 253, `2026-12-09T08:30:09Z`) to the worktree's `benchmark/macro_gate_history.jsonl`. When a caller explicitly passes a `macro_gate_path` to `BenchmarkRecorder(...)`, `snapshot_macro_gate()` should not override an explicit path with `_discover_macro_gate()`.

---

### Task 10: Legacy Migration & Quarantine Integrity
- **Classification:** **`VERIFIED`**
- **Evidence:**
  - `LivePositionTracker.load` (`stigma/execution_notifier.py:920-971`) partitions `active_positions`, `pending_positions`, `cooldowns`, and `cursors` via `is_canonical_strategy_id(k)` (`lines 818-829`).
  - Verified in `reports/live_positions.quarantine.json` (`lines 1-89`): all **13** legacy 2-part cooldowns and **66** legacy 2-part cursors were preserved verbatim with `"reason": "LEGACY_NON_UNIQUE_STRATEGY_KEYS_QUARANTINED_PHASE1"`, while `reports/live_positions.cursors.json` and `reports/live_positions.cooldowns.json` in the worktree were reset to `{}` with zero false strategy assignments and zero data loss.

---

### Task 11: Independent Test Suite Execution & Test Quality Audit
- **Classification:** **`PARTIALLY_VERIFIED`**
- **Independent Execution Result:**
  - Executed `python -m pytest -v --tb=short` independently in `C:/Users/piard/Documents/antigravity/calm-mendeleev/stigma-phase1`.
  - Result: **`78 passed, 0 failed in 13.90s`** (`12` tests in `tests/test_phase1_integrity.py` + `66` tests in `tests/test_stigma_quant.py`).
- **Critical Evaluation of Test Quality (Real Code Paths vs. Helper/Mock Testing):**
  - **Strong Real-Path Tests Verified:**
    - `test_evaluate_feature_window_propagates_m15_from_timeframe_minutes` (`test_phase1_integrity.py:271-303`) spies on `evaluate_stigma_trigger` inside the real `evaluate_closed_bar` -> `evaluate_feature_window` chain and runs real `backtest(...)` on M15 and H1 DataFrames.
    - `test_walk_forward_selection_blocks_oos_and_full_leakage` (`lines 400-445`) runs the real `run_matrix.evaluate_wf_split` end-to-end on two 600-bar OHLC series where the final 20% OOS slice is mutated by `+25%` and proves `selection_verdict` is bit-identical and `"full"` is absent.
    - `test_scanner_paper_and_backtest_end_to_end_parity` (`tests/test_stigma_quant.py:73-136`, 18 parametrized cases) exercises the real `scan_whitelisted_strategies` -> `LivePositionTracker` -> JSON disk persistence/reload -> `LivePerformanceTracker` against `backtest(...)` bit-for-bit.
    - `test_benchmark_attribution_schema_v3_and_legacy_honesty` (`test_phase1_integrity.py:570-696`) exercises real `LivePerformanceTracker`, `BenchmarkRecorder.sync()`, `watcher.log` regex backfill, and `generate_markdown_report`.
  - **Test Coverage Gaps Identified (Severity: LOW-MEDIUM):**
    1. In `test_scanner_runs_multiple_strategies_same_symbol_mode_independently` (`test_phase1_integrity.py:187-227`), `pipeline.evaluate_live_entry` is monkeypatched with `fake_decision`. While this validly tests scanner loop isolation, deduplicator isolation, and tracker queueing across 2 strategies on `NAS100`, it does not run the unmocked `External_Begonya_Macro` `CausalMacroTimeline` inside `scan_whitelisted_strategies`.
    2. In `test_macro_causality_blocks_future_snapshots_and_marks_no_data` (`lines 309-368`), synthetic test snapshots use UTC `+00:00` strings (`"2026-11-09T17:35:00+00:00"`), whereas real Begonya `payload["timestamp"]` strings are naive local TRT (`"2026-11-09 20:05:14"`), which is why the single-file naive timestamp UTC+3 offset issue (Task 5) was not caught by tests.
    3. No test asserted the exact runnable count on the generated production `reports/whitelist.json` (`9` runnable due to `HISTORICAL_WHITELIST_LEAKED_OOS` being in `DEFAULT_SCANNER_ALLOWED_STATUSES`), because `test_whitelist_and_discovery_separation_blocks_unapproved_from_scanner` used a synthetic 3-item registry without a `HISTORICAL_WHITELIST_LEAKED_OOS` item.

---

### Task 12: Complete List of the 8 `FORWARD_CANDIDATE` Entries & Mapping to the 4 Target Hypotheses
- **Classification:** **`VERIFIED`**
- **Source:** `reports/whitelist.json:7-184` (generated by `scripts/build_full_universe.py:127-184`). All 8 entries have `lifecycle_status: "FORWARD_CANDIDATE"` and `confirmed_positive_edge: false`:

| # | `strategy_id` | Symbol | TF | Strategy Mode | Macro Mode | Source | Priority Tag | Target Hypothesis Mapping |
|---|---|---|---|---|---|---|---|---|
| 1 | `MT5:NAS100:M15:OU_ONLY:Autonomous:stigma-phase1-v1@2b3791315279` | `NAS100` | `M15` | `OU_ONLY` | `Autonomous` | `MT5` | `PRIORITY_1_OU` | **Hypothesis 1 (`NAS100 M15 OU`)** — Baseline price-only OU without macro filter |
| 2 | `MT5:NAS100:M15:OU_ONLY:EMA200_Direction:stigma-phase1-v1@2b3791315279` | `NAS100` | `M15` | `OU_ONLY` | `EMA200_Direction` | `MT5` | `PRIORITY_1_OU` | **Hypothesis 1 (`NAS100 M15 OU`)** — Isolates internal 200-EMA directional filter (what legacy Phase 4/5 mislabeled as `Begonya_Macro`) |
| 3 | `MT5:NAS100:M15:OU_ONLY:External_Begonya_Macro:stigma-phase1-v1@2b3791315279` | `NAS100` | `M15` | `OU_ONLY` | `External_Begonya_Macro` | `MT5` | `PRIORITY_1_OU` | **Hypothesis 1 (`NAS100 M15 OU`)** — True causal external Begonya `SPX` gate (`macro_ts <= decision_ts`) |
| 4 | `MT5:USDJPY:H1:OU_ONLY:Autonomous:stigma-phase1-v1@2b3791315279` | `USDJPY` | `H1` | `OU_ONLY` | `Autonomous` | `MT5` | `PRIORITY_1_OU` | **Hypothesis 2 (`USDJPY H1 OU`)** — Baseline price-only OU (Note: was `REJECTED` in historical Phase 5 matrix; included here as clean control arm for ablation) |
| 5 | `MT5:USDJPY:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@2b3791315279` | `USDJPY` | `H1` | `OU_ONLY` | `EMA200_Direction` | `MT5` | `PRIORITY_1_OU` | **Hypothesis 2 (`USDJPY H1 OU`)** — Isolates internal 200-EMA directional filter (the actual rule behind legacy `USDJPY_H1_OU_ONLY_Begonya_Macro`) |
| 6 | `MT5:USDJPY:H1:OU_ONLY:External_Begonya_Macro:stigma-phase1-v1@2b3791315279` | `USDJPY` | `H1` | `OU_ONLY` | `External_Begonya_Macro` | `MT5` | `PRIORITY_1_OU` | **Hypothesis 2 (`USDJPY H1 OU`)** — True causal external Begonya `USDJPY` gate |
| 7 | `BINANCE:BTCUSDT:H1:OU_ONLY:Autonomous:stigma-phase1-v1@2b3791315279` | `BTCUSDT` | `H1` | `OU_ONLY` | `Autonomous` | `BINANCE` | `PRIORITY_2_OU` | **Hypothesis 3 (`BTCUSDT H1 OU`)** — Secondary priority crypto OU baseline (Autonomous only; EMA200/External variants not expanded here) |
| 8 | `MT5:USDJPY:M15:MOM_ONLY:Autonomous:stigma-phase1-v1@2b3791315279` | `USDJPY` | `M15` | `MOM_ONLY` | `Autonomous` | `MT5` | `SEPARATE_MOM_RESEARCH` | **Hypothesis 4 (`USDJPY M15 MOM_ONLY`)** — Separate non-OU momentum track (Autonomous arm; note that its `EMA200_Direction` sibling sits in `historical_whitelisted_strategies` as `HISTORICAL_WHITELIST_LEAKED_OOS`) |

---

## 3. Summary of Concrete Findings Requiring Awareness Before Merge / Phase 2

1. **[MEDIUM] `HISTORICAL_WHITELIST_LEAKED_OOS` in `DEFAULT_SCANNER_ALLOWED_STATUSES` (`stigma/walk_forward.py:59-63`):**
   Allows 1 leaked-OOS historical strategy (`USDJPY M15 MOM_ONLY EMA200_Direction`, which failed in-sample Train/Val) to run alongside the 8 `FORWARD_CANDIDATE` strategies when `--scan-whitelist` is invoked without `--allow-status FORWARD_CANDIDATE`.
2. **[MEDIUM] Timezone-Naive Local TRT Strings in Single-File Macro Mode (`stigma/macro_gate.py:58-59, 128-137`):**
   `CausalMacroTimeline.from_jsonl` is safe because JSONL `recorded_at` is UTC-aware, **but** `from_single_file` reads `payload["timestamp"]` (naive TRT `UTC+3`) and tags it as `UTC`, shifting single-file snapshot timestamps +3 hours into the future.Also, `BenchmarkRecorder.snapshot_macro_gate()` (`stigma/benchmark_recorder.py:153`) falls back to `_discover_macro_gate()` even when an explicit non-existent `macro_gate_path` was passed to `__init__`.
3. **[MEDIUM] Secondary Risk Parameters Not Wired from `configs/research.json` (`stigma/position_engine.py:99, 108-109`; `stigma/execution_notifier.py:1011, 1035, 1198`):**
   `trail_atr_multiple`, `extend_hold_floating_r`, and `extend_hold_multiplier` are in `research.json` (affecting `config_hash`) but hardcoded in `position_engine.py`; `sl_cooldown_bars` and `max_same_currency_exposure` are read from `os.environ` in `LivePositionTracker` rather than `research.json`.
4. **[LOW-MEDIUM] Shared Portfolio Currency Cap Across Multi-Macro Variants (`stigma/execution_notifier.py:1028-1053`):**
   Running 3 macro variants of `USDJPY H1 OU` simultaneously in one `LivePositionTracker` shares the `MAX_SAME_CURRENCY_EXPOSURE=2` limit, which can censor the 3rd variant's paper signal when the other 2 variants are open in the same direction.

---

## 4. Final Independent Acceptance Decision & Mandatory Answers

### FINAL DECISION: `CONDITIONALLY_ACCEPTED`

*(Rationale: All 7 core architectural research-integrity defects from baseline — 2-part key collisions, broken M15→H1 `dynamic_time_stop` propagation, EMA200 masquerading as `Begonya_Macro`, retroactive future macro attribution on 65 historical trades, OOS/Full leakage in walk-forward selection, 66-strategy fabricated `WHITELISTED` status, and unverified counterfactual rejection claims — are genuinely fixed in real execution flows and verified by 78 passing tests. However, the 3 Medium-severity boundary gaps documented in Section 3 prevent an unconditional `ACCEPTED_FOR_MERGE` without either a small pre-merge cleanup or explicit CLI flag discipline.)*

1. **Phase 1 gerçekten güvenilir mi?**
   **Çekirdek araştırma motoru (`quant_engine`, `decision`, `backtest_engine`, `walk_forward`, `run_matrix`, `benchmark_recorder` JSONL akışı) yüksek düzeyde güvenilirdir.** M15/H1 `dynamic_time_stop` yayılımı, `Train+Val` seçim izolasyonu, 6 parçalı `StrategyIdentity` ayrımı ve JSONL tabanlı nedensel makro kontrolü gerçek kod akışında sağlamdır. Yalnızca yukarıda belgelenen 3 orta seviye sınır durumu (varsayılan tarayıcı izin listesinde `HISTORICAL_WHITELIST_LEAKED_OOS` bulunması, tekil JSON makro dosyasında saatsiz TRT damgasının UTC sanılması ve `position_engine`/`LivePositionTracker` içindeki ikincil risk sabitlerinin `cfg` yerine sabit/`os.environ` okunması) dikkat gerektirmektedir.

2. **Hangi düzeltmeler gerçek kod akışında doğrulandı?**
   - **6-parçalı `StrategyIdentity` izolasyonu:** `run_pipeline.py` tarayıcısı, `backtest_engine.py`, `SignalDeduplicator`, `LivePositionTracker` (aktif/bekleyen pozisyonlar, cursor, cooldown), `LivePerformanceTracker` (Schema v3 + `by_strategy`) ve `BenchmarkRecorder` üzerinde doğrulandı.
   - **Yıkıcı olmayan Legacy Quarantine:** `66` eski cursor ve `13` eski cooldown kaydının veri kaybı olmadan `reports/live_positions.quarantine.json` dosyasına taşındığı doğrulandı.
   - **M15 / H1 Timeframe yayılımı:** `run_pipeline.py` ve `run_matrix.py` -> `backtest_engine.py` -> `decision.py` -> `quant_engine.py` -> `dynamic_time_stop` gerçek çağrı zincirinde doğrulandı.
   - **Walk-Forward OOS ve Full sızıntı engeli:** `run_matrix.py` ve `run_pipeline.py` içinden `res_full` seçiminin kaldırıldığı ve kararın yalnızca `select_walk_forward_candidate(train, val)` üzerinden üretildiği doğrulandı.
   - **JSONL Makro Nedenselliği ve EMA200 ayrımı:** `EMA200_Direction` ile `External_Begonya_Macro`'nun ayrıldığı ve `macro_gate_history.jsonl` üzerinden 2026-11-09 öncesi 65 işlemin gelecekten veri almayıp `NO_DATA` olduğu doğrulandı.
   - **Discovery / Rejected engeli ve Benchmark dürüstlüğü:** 52 `DISCOVERY_CANDIDATE`, 37 `HISTORICAL_REJECTED` ve 12 `HISTORICAL_INCONCLUSIVE` kaydın tarayıcıdan engellendiği; eski 172 işlemde bilinmeyen alanların `null` bırakıldığı ve doğrulanmamış filtre vetolarının `verified_counterfactual_correct_rejections_count: 0` olarak raporlandığı doğrulandı.

3. **Hangi sorunlar yalnızca test veya rapor seviyesinde kaldı?**
   - `configs/research.json` içine eklenen `momentum.trail_atr_multiple`, `risk.extend_hold_floating_r`, `risk.extend_hold_multiplier` (`position_engine.py` içinde hala hardcoded) ve `risk.sl_cooldown_bars` / `risk.max_same_currency_exposure` (`LivePositionTracker` içinde `cfg` yerine `os.environ`'dan okunuyor) alanları şema/hash seviyesinde kalmış, alt yürütme fonksiyonlarına bağlanmamıştır.
   - Raporlarda `whitelist.json` özeti üzerinden `6` `HISTORICAL_WHITELIST_LEAKED_OOS` ve `38` `HISTORICAL_REJECTED` sayıları verilmiş, ancak yükleyici (`load_and_filter_strategy_registry`) tekilleştirmesi sonrası `1` `HISTORICAL_WHITELIST_LEAKED_OOS` kaydının (`USDJPY M15 MOM_ONLY EMA200_Direction`) varsayılan tarayıcıda hala aktif (`9` çalıştırılabilir strateji) kaldığı raporda belirtilmemiştir.
   - Tekil makro dosyası (`--macro-file gate.json`) modunda Begonya'nın timezone-naive TRT zaman damgasının UTC olarak yorumlanması hatası, testlerde `+00:00` sentetik zaman damgası kullanıldığı için yakalanmamıştır.

4. **Kaç test bağımsız olarak çalıştırıldı ve sonucu ne?**
   İzole worktree ortamında **78 test** (`12` Phase 1 bütünlük testi + `66` temel/parite testi) bağımsız olarak çalıştırıldı; **78 PASSED, 0 FAILED** (`13.90s`) sonucu elde edildi.

5. **Sekiz forward candidate tam olarak hangileri?**
   1. `MT5:NAS100:M15:OU_ONLY:Autonomous:stigma-phase1-v1@2b3791315279` (`PRIORITY_1_OU`)
   2. `MT5:NAS100:M15:OU_ONLY:EMA200_Direction:stigma-phase1-v1@2b3791315279` (`PRIORITY_1_OU`)
   3. `MT5:NAS100:M15:OU_ONLY:External_Begonya_Macro:stigma-phase1-v1@2b3791315279` (`PRIORITY_1_OU`)
   4. `MT5:USDJPY:H1:OU_ONLY:Autonomous:stigma-phase1-v1@2b3791315279` (`PRIORITY_1_OU`)
   5. `MT5:USDJPY:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@2b3791315279` (`PRIORITY_1_OU`)
   6. `MT5:USDJPY:H1:OU_ONLY:External_Begonya_Macro:stigma-phase1-v1@2b3791315279` (`PRIORITY_1_OU`)
   7. `BINANCE:BTCUSDT:H1:OU_ONLY:Autonomous:stigma-phase1-v1@2b3791315279` (`PRIORITY_2_OU`)
   8. `MT5:USDJPY:M15:MOM_ONLY:Autonomous:stigma-phase1-v1@2b3791315279` (`SEPARATE_MOM_RESEARCH`)

6. **Phase 2 araştırmasına geçmek için engel var mı?**
   **Çevrimdışı (offline) tarihsel Phase 2 OU walk-forward araştırmasına (`NAS100 M15 OU`, `USDJPY H1 OU`, `BTCUSDT H1 OU` üzerinde `Autonomous` ve `EMA200_Direction` modlarıyla) geçmek için hiçbir kritik engel YOKTUR** — çünkü bu akışta M15/H1 yayılımı, `Train+Val` seçim izolasyonu ve `config_hash` bağlantısı tam olarak çalışmaktadır.
   Ancak canlı/paper tarayıcıyı (`--scan-whitelist`) veya tekil dış makro dosyasını devreye almadan önce şu 3 küçük koşula dikkat edilmelidir:
   - Paper tarayıcı çalıştırılırken eski sızıntılı stratejinin (`HISTORICAL_WHITELIST_LEAKED_OOS`) taranmaması için `--allow-status FORWARD_CANDIDATE` kullanılmalı (veya `HISTORICAL_WHITELIST_LEAKED_OOS` varsayılan izin kümesinden çıkarılmalı),
   - Çoklu makro varyantları aynı anda paper tarayıcıda izlenirken `MAX_SAME_CURRENCY_EXPOSURE=2` limitinin aynı paritedeki 3. varyantı sansürlememesi sağlanmalı,
   - Dış Begonya makro verisi okunurken tekil `macro_bias_gate.json` yerine UTC `recorded_at` damgalı `macro_gate_history.jsonl` kullanılmalı (veya naive TRT zaman damgası parser'da reddedilmeli/dönüştürülmeli).
