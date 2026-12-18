# Prospective Forward Test Protocol (`HYP-STIGMA-OU-H1-001`)

- **Start Date:** Upon explicit user approval (prospective only; no retroactive data).
- **Minimum Sample Size:** `N >= 30` closed `schema_version=2` trades.
- **Minimum Duration:** `60` calendar days.
- **Data Source:** Live closed-bar MT5 / Binance feeds via `stigma/decision.py`.
- **Cost Model:** `CONFIGURED_SPREAD_COMMISSION_SLIPPAGE_PROXY` (deducted once per trade).
- **Success Criteria:** Net expectancy `> 0.0R` with 95% Bootstrap CI lower bound `> 0.0R` and Profit Factor `> 1.15`.
- **Failure Criteria:** Net expectancy `<= 0.0R` at `N >= 30`, or Max Drawdown `> 15.0R`.
- **Parameter Freeze Rule:** No parameters may be modified after test start. Any parameter change terminates the experiment and requires a new hypothesis ID.
