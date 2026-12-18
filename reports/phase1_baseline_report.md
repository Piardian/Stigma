# Stigma Phase 1 — Baseline & Source Code Integrity Audit Report

## 1. Repository & Baseline Identification

- **Source Repository Path:** `C:\Users\piard\Desktop\StigmaProject`
- **Isolated Phase 1 Worktree Path:** `C:\Users\piard\Documents\antigravity\calm-mendeleev\stigma-phase1`
- **Isolated Phase 1 Branch:** `phase1/research-integrity-isolation`
- **Baseline Branch:** `main`
- **Baseline Commit Hash:** `ededc63870f0ee03e6c2210673384d178079c1b1` (`feat(risk): add persisted 4-bar SL cooldown across live tracker and backtest`)
- **Active Daemon / Live Process Safety:** 15 active Python background processes were observed on the host machine. In strict compliance with Phase 1 operational safety constraints, **no live processes, Task Scheduler jobs, broker terminals, or main working tree files were stopped, touched, or overwritten**. All existing uncommitted user modifications on `main` (`run_pipeline.py`, `stigma/benchmark_recorder.py`, `stigma/data/clock_alignment.py`, `stigma/data/mt5_data.py`, `stigma/execution_notifier.py`, `stigma/position_engine.py`, `stigma/quant_engine.py`, and benchmark/tracker JSON artifacts) were preserved untouched in `C:\Users\piard\Desktop\StigmaProject` and cloned into the isolated worktree `phase1/research-integrity-isolation`.
- **Baseline Test Suite Result (Pre-Fix):** `66 passed, 388 warnings in 7.97s` (`tests/test_stigma_quant.py`). Despite passing unit tests, deep code inspection verified **7 systemic research-integrity and strategy-isolation defects** across the codebase.

---

## 2. Verified Phase 1 Defects in Local Source Code

### A. Strategy Identity & Tracker Collision (`FAIL` at Baseline)
- **Verified Code Locations:**
  - `stigma/execution_notifier.py`: `SignalDeduplicator._make_key` (`f"{symbol}:{strategy_mode}:{bar_time}"`) and `LivePositionTracker._make_key` (`f"{symbol.upper()}:{strategy_mode.upper()}"`).
  - `reports/live_positions.cursors.json` (66 legacy 2-part keys like `"NAS100:OU_ONLY"`, `"USDJPY:MOM_ONLY"`).
  - `reports/live_positions.cooldowns.json` (13 legacy 2-part keys).
- **Impact:** Any two strategies sharing `(symbol, strategy_mode)` — such as `NAS100_M15_OU_ONLY_Autonomous` vs `NAS100_M15_OU_ONLY_Begonya_Macro`, or `M15` vs `H1` variants, or two config versions — overwrote each other's bar cursor, blocked each other's open/pending positions, triggered cross-strategy SL cooldowns, and suppressed each other's signals in `SignalDeduplicator`.

### B. Broken Timeframe Propagation (`FAIL` at Baseline)
- **Verified Code Locations:**
  - `stigma/decision.py` line 21 & 52: `evaluate_feature_window` accepted `timeframe_minutes=60` (used only for `next_time` session checks) and **never passed `timeframe=` into `evaluate_stigma_trigger(...)`**.
  - `stigma/quant_engine.py` line 345 & 380: `evaluate_stigma_trigger` and `dynamic_time_stop` defaulted `timeframe: str = "H1"`. Furthermore, `dynamic_time_stop` checked `if str(timeframe).upper() == "M15": ...` and silently fell back to H1 (`clip(2.0 * half_life, 6, 24)`) for everything else.
- **Impact:** Every single M15 backtest, walk-forward matrix evaluation, and live scanner evaluation silently executed with H1's `dynamic_time_stop` (`6..24` bars instead of M15's `16..48` bars).

### C. Macro Causality & Mislabeling (`FAIL` at Baseline)
- **Verified Code Locations:**
  - `run_matrix.py` line 247 & `run_pipeline.py` line 178 & `stigma/decision.py` line 51: Strategies labeled `"Begonya_Macro"` did **not** read external Begonya macro data at all; they passed `macro_bias="dynamic"`, which computed `1 if Close > EMA200 else -1` (an internal price trend filter).
  - `stigma/benchmark_recorder.py` lines 299 & 319–327: `_resolve_macro_for_event` initialized `chosen = timeline[0][1]` (earliest macro snapshot in history, recorded on **2026-11-09T17:35:32Z**) even when `ev_ts < timeline[0][0]`, or fell back to `timeline[-1][1]` (most recent future snapshot) when `ev_ts` was missing, and defaulted unparsed timestamps to `0.0`.
- **Impact:**
  1. `Begonya_Macro` backtest/scanner results were actually internal `EMA200_Direction` results, creating false attribution to external macro intelligence.
  2. In `benchmark_records.json`, **65 historical trades occurring between 2026-10-20 and 2026-11-09** were retroactively assigned the future `2026-11-09 20:05:14` macro snapshot (severe look-ahead leakage in benchmark macro attribution).

### D. Walk-Forward OOS & Full-Sample Selection Leakage (`FAIL` at Baseline)
- **Verified Code Locations:**
  - `run_matrix.py` lines 142–151 & 280–286: Evaluated `res_full = backtest(df, ...)` (which includes the 20% OOS slice) and selected `"WHITELISTED"` using:
    `oos_ok = (trades_oos >= min_oos and oos_net > 0 and oos_pf >= 1.15)` and `insample_or_full_ok = (insample_net > 0) or (full_net > 0)`.
- **Impact:**
  1. OOS was directly used as the primary model-selection filter across 56 combinations and multiple iterative calibration phases (Phases 2–5 in `reports/implementation_audit.md`), contaminating the historical OOS window.
  2. Strategies with **negative in-sample PnL** (e.g., `USDJPY_M15_MOM_ONLY` had Train PnL `-4.82` and Val PnL `-5.12`, total in-sample `-9.94`) were rescued into `"WHITELISTED"` because their OOS PnL (`+12.23`) pulled `full_net` (`+2.29`) slightly above zero.

### E. Whitelist & Discovery Conflation (`FAIL` at Baseline)
- **Verified Code Locations:**
  - `scripts/generate_expanded_whitelist.py` line 116 & `scripts/build_full_universe.py` line 192: Both scripts stamped `"status": "WHITELISTED"` onto 66 strategies across 33 instruments — including combinations that were `REJECTED` or `INCONCLUSIVE` in `walk_forward_matrix.json` and 48+ completely untested combinations with `oos_metrics.trades = 0`.
  - `run_pipeline.py` line 104, 241, 323: `scan_whitelisted_strategies` executed all 66 entries indiscriminately while Telegram startup messages still claimed `"6 Onaylı Whitelist Stratejisi"`.

### F. Configuration Drift (`FAIL` at Baseline)
- **Verified Code Locations:**
  - `configs/research.json` contained stale Phase 1 prototype values (`random_walk_veto: [0.46, 0.54]`, `hurst_max: 0.46`, `variance_ratio_max: 0.92`, `half_life_max: 30.0`, `stop_atr_multiple: 1.2`) and **was not imported anywhere in Python code**.
  - `stigma/quant_engine.py` and `stigma/decision.py` hardcoded different active values (`0.47..0.53`, `VR 0.95..1.05`, `half_life_max: 40.0`, `OU stop 1.4 ATR`, `MOM stop 1.6 ATR`, `cost gate 3.5x`). No `config_hash` was recorded in experiments.

### G. Benchmark Attribution & Counterfactual Overclaiming (`FAIL` at Baseline)
- **Verified Code Locations:**
  - `reports/performance_tracker.json`: Out of 172 closed historical trades, 157 are schema v1 (missing `strategy_id`, `strategy_mode`, `macro_mode`, `entry_time`, `config_hash`) and 15 are schema v2 (still missing `strategy_id` and `config_hash`).
  - `stigma/benchmark_recorder.py` lines 267–268: `_backfill_from_watcher_log` fabricated `"timeframe": "H1" if sym == "BTCUSDT" else "M15"` and `"macro_mode": "Begonya_Macro"` for unattributed log lines.
  - `stigma/benchmark_recorder.py` line 497 & `benchmark_reporter.py` line 33: Classified 971 unverified filter/session vetoes (`SESSION_CLOSED`, `STRATEGY_MODE_VETO`, etc.) as `"CORRECT_REJECTION"` ("Doğru Redler") without any counterfactual forward price verification.
