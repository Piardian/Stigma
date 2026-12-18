# Statistical Test Specification (`HYP-STIGMA-OU-H1-001`)

- **Minimum Sample Size:** `N >= 30` eligible closed trades.
- **Minimum Duration:** `60` calendar days from prospective start.
- **Locked Bootstrap Method:** **Moving Block Bootstrap** (selected over stationary bootstrap for deterministic fixed-length blocks).
  - **Iterations:** `10,000`
  - **Confidence Level:** `95%` (2.5th and 97.5th percentiles)
  - **Fixed Block Length:** `L = 3` consecutive trades (ordered by `exit_time`)
  - **Random Seed:** `42` (`random.seed(42)`)
  - **Same-Day & Cross-Symbol Dependency:** Because 24 symbols (14 FX + 10 Crypto) can trigger on the same calendar day during macro shocks, trades are ordered chronologically and resampled in contiguous blocks of `L = 3` to preserve short-term serial and cross-symbol clustering.
  - **Limitations:** Fixed `L = 3` may understate multi-day regime persistence if >3 trades cluster in a single macro event; therefore, daily-aggregated PnL CI will also be reported as a sensitivity check.
- **Success Criteria (ALL required):**
  - Net Expectancy `> 0.0R`
  - 95% Moving-Block-Bootstrap CI Lower Bound `> 0.0R`
  - Profit Factor `> 1.15`
  - Max Drawdown `<= 15.0R`
- **Failure / Inconclusive Rules:**
  - If `N < 30` or `< 60` days: classify `INCONCLUSIVE`.
  - If `N >= 30` and 95% CI includes `0.0`: **NOT** successful.
