# Whitelist & Scanner Code Audit

## 1. Confirmed Defects
1. **Unconditional Whitelisting (`scripts/generate_expanded_whitelist.py:62-119`):**
   - `EXPANDED_SPECS` (68 entries) are all written to `reports/whitelist.json` with `"status": "WHITELISTED"` regardless of OOS performance.
   - Missing entries in `walk_forward_matrix.json` default to `trades: 0, net_pnl: 0.0, avg_r: 0.0, expectancy: 0.0` and are still marked `WHITELISTED`.
   - Verified in `reports/whitelist.json`: **68 total entries**, of which **52 have 0 OOS trades** and **59 have <= 0 OOS Net PnL**.
2. **`avg_r` Schema/Key Mismatch (`scripts/generate_expanded_whitelist.py:99-100`):**
   - `oos_m.get("avg_r", 0.0)` resolves to `0.0` even when `oos_m.get("expectancy")` is non-zero (e.g., `USDJPY_M15_MOM_ONLY_Autonomous` has `avg_r: 0.0` and `expectancy: 0.8733`).
3. **H1 Minimum Trade Count Mismatch (`run_matrix.py:261` vs `280, 389`):**
   - Line 261 comment states `# 1. OOS Trades: >= 10 for M15, >= 8 for H1`, while line 280 enforces `min_oos = 6 if tf == "H1" else 10` and line 389 records `">= 10 for M15, >= 6 for H1"`.
4. **Scanner Lacks Evidence Gating (`run_pipeline.py:90-104`):**
   - `scan_whitelisted_strategies()` loads `whitelisted_strategies` from `reports/whitelist.json` and scans all 68 entries without filtering out zero-trade or negative-OOS-PnL strategies or validating JSON schema.

## 2. Closed-Bar & Decision Integrity (`stigma/decision.py`)
- `prepare_decision_window()` (L15-19) slices `history.iloc[-350:]` and enforces monotonic increasing, duplicate-free timestamps.
- `evaluate_feature_window()` (L21-54) requires `MIN_BARS = 150`, evaluates only the final closed bar, and checks session eligibility at `f.index[-1] + pd.Timedelta(minutes=timeframe_minutes)` (next bar open).
