# Stigma Phase 1 — Remaining Risks & Phase 2 OU Research Prerequisites

## 1. Remaining Methodological & Data Limitations (Documented Honestly)

Although all 7 mandatory Phase 1 software and research-integrity defects have been resolved and verified by 78 automated tests in the isolated worktree, the following empirical and operational realities remain before any positive edge can be claimed:

1. **Historical OOS Window Contamination (Phases 2–5):**
   - Historical market bars previously used in `walk_forward_matrix.json` had their final 20% OOS slice repeatedly inspected during Phases 2–5 threshold and feature adjustments (Kalman $Q/R$, flat slope lock, midpoint reclaim, runner trailing), and M15 runs suffered from the pre-Phase-1 H1 `dynamic_time_stop` fallback bug.
   - **Mitigation in Phase 1:** Historical entries are quarantined under `HISTORICAL_WHITELIST_LEAKED_OOS` with `confirmed_positive_edge = False`. Phase 2 OU research must re-run clean leak-free Train/Validation evaluations (with `M15` `dynamic_time_stop` properly active) and lock parameters *before* touching a fresh chronological holdout / forward paper cohort.

2. **Limited Historical Coverage of External Begonya Macro Archive (`macro_gate_history.jsonl`):**
   - Local archival of `macro_bias_gate.json` in `benchmark/macro_gate_history.jsonl` begins on **`2026-11-09T17:35:32+00:00`** (252 snapshots).
   - Multi-year historical OHLC backtests prior to `2026-11-09` have **no causal external Begonya macro snapshots** (`status = "NO_DATA"`).
   - **Implication for Phase 2:** Multi-year historical OU backtests can causally evaluate `Autonomous` and `EMA200_Direction` (now properly separated as an internal price filter), whereas `External_Begonya_Macro` attribution can only be evaluated on post-`2026-11-09` bars and forward shadow/paper cohorts unless a verified point-in-time historical macro dataset is reconstructed without look-ahead.

3. **OHLC Bar Simulation vs. Microstructure / Tick Execution:**
   - Both `backtest_engine.py` (`OHLC_BAR_SIMULATION`) and `LivePositionTracker` (`OHLC_PAPER_SIMULATION`) evaluate intrabar stops and targets from closed OHLC bars using conservative stop-first tie-breaking and fixed spread/commission/slippage proxies.
   - Dynamic news spread widening, intrabar tick sequencing when both TP1 and breakeven stop lie inside a single bar, and overnight swap/funding rates are not tick-modeled.

4. **Unmigrated Live Background Watcher on `main`:**
   - Per Phase 1 safety rules ("Canlı daemon/process durumunu değiştirme", "Üretim ortamına deploy veya mevcut branch'e merge yapma"), the user's running Python processes in `C:\Users\piard\Desktop\StigmaProject` (`main`) were intentionally left untouched.
   - Until the user stops the legacy watcher and merges `phase1/research-integrity-isolation`, the live background process on `main` still runs pre-Phase-1 code.

5. **Legacy Historical Trade Records (`172` trades in `performance_tracker.json`):**
   - The 172 historical closed trades recorded prior to Phase 1 lack unique `strategy_id` and `config_hash` (and 157 schema-v1 trades lack `strategy_mode`, `macro_mode`, and `entry_time`). Per Phase 1 rules, those unknown fields were left `null` rather than guessed, so historical paper trades cannot be used as clean strategy-attributed edge proof.

---

## 2. Preserved Research Scope & Prerequisites for Phase 2 OU Positive Edge Research

The separated registry (`reports/whitelist.json` v7.0.0-phase1-isolated) preserves the exact target scope as `FORWARD_CANDIDATE` (`confirmed_positive_edge: False`):

### Priority 1 (Primary OU Research):
- `NAS100` `M15` `OU_ONLY` (`Autonomous`, `EMA200_Direction`, `External_Begonya_Macro`)
- `USDJPY` `H1` `OU_ONLY` (`Autonomous`, `EMA200_Direction`, `External_Begonya_Macro`)

### Priority 2 (Secondary OU Research):
- `BTCUSDT` `H1` `OU_ONLY` (`Autonomous`)

### Separate Non-OU Track:
- `USDJPY` `M15` `MOM_ONLY` (`Autonomous`) — *Note: Failed strict Train+Val check in historical matrix (`Train PnL = -4.82`); requires independent diagnosis before any deployment consideration.*

### What Is Required Next to Start Phase 2 OU Research Cleanly:
1. Run clean offline historical datasets (frozen CSV/Parquet snapshots with SHA-256 data hashes) for **NAS100 M15**, **USDJPY H1**, and **BTCUSDT H1** through the fixed Phase 1 `evaluate_wf_split` pipeline (where `M15` `dynamic_time_stop` now properly propagates and `OOS`/`Full` leakage is blocked).
2. Pre-register any OU hypothesis adjustments strictly on the `Train` (60%) and `Validation` (20%) splits, accounting for multiple-testing degrees of freedom.
3. Evaluate the locked candidate once on an untouched chronological `OOS` window (requiring sufficient statistical power, e.g., $N \ge 30$ OOS trades + positive post-cost expectancy and bootstrap confidence intervals) followed by isolated Schema-v3 forward shadow/paper tracking.

**Current Edge Status:** `CONFIRMED_POSITIVE_EDGE: NONE`
