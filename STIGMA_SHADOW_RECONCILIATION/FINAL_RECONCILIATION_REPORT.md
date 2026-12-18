# STIGMA — Shadow Trade Ledger Reconciliation & Performance Forensic Audit

## 1. Executive Summary
1. **176 vs 222 Discrepancy Resolved:** `tp_count (86) + sl_count (85) + breakeven_count (5) = 176` closed trades. `time_stop_count (46)` is **not mutually exclusive**—[stigma/execution_notifier.py](file:///C:/Users/piard/Desktop/StigmaProject/stigma/execution_notifier.py#L506-L520) increments `time_stop_count` independently of `tp/sl/be`, producing `176 + 46 = 222`. There are **0 duplicate trades**.
2. **Gross-to-Net Reconciliation:** Recomputed totals from the 176 `history` records in [performance_tracker.json](file:///C:/Users/piard/Desktop/StigmaProject/reports/performance_tracker.json) are **`+22.23R` gross**, **`+0.73R` net**, and **`+667.89 USD` net PnL** (matching reported `+22.225R`, `+0.7424R`, `+667.89` within 2-decimal rounding).
3. **Cost Drag & Risk:** Transaction cost proxies consume **`21.50R` (96.7% of gross R)**. Net expectancy is **`+0.0041R/trade`** with **95% Bootstrap CI `[-0.1448, +0.1494]`** (straddling zero), **Profit Factor `1.0096`**, and **Max Drawdown `26.37R`** (36x larger than net R).
4. **Strategy Fragmentation:** The 176 trades are fragmented across **65** `(symbol, tf, strategy_mode, macro_mode)` groups (average 2.7 trades/group; **0 groups** have >= 20 trades).

## 2. Final Classification
- **`POSITIVE_BUT_UNCONFIRMED`** (nominal `+0.73R` / `+667.89 USD`, but 95% CI `[-0.1448, +0.1494]` straddles zero and MaxDD is `26.37R`)
- **`INSUFFICIENT_SAMPLE`** (all 65 strategy groups have < 20 trades)
