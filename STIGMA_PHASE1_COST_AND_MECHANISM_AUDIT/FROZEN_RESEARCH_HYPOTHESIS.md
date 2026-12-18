# Frozen Research Hypothesis (Single Candidate)

- **Hypothesis ID:** `HYP-STIGMA-OU-H1-001`
- **Mechanism:** `OU_MEAN_REVERSION` (`OU_ONLY`) on `H1` timeframe.
- **Rationale:** `OU_ONLY` (`+3.09R` over 7 `schema_version=2` trades) is the only labeled mechanism with positive net R, whereas `MOM_ONLY` is `-3.99R` over 12 trades. However, `N = 7` is `INSUFFICIENT_SAMPLE`, so this is a **frozen hypothesis for prospective testing**, NOT a validated edge.
- **Entry Rules:** Closed-bar `stigma/decision.py` (`WINDOW_BARS=350`, `MIN_BARS=150`), `OU_MEAN_REVERSION` regime, valid OU half-life, `z_k` trigger, `Autonomous` macro mode (`macro_bias=0`).
- **Exit Rules:** `stigma/position_engine.py` standard TP1 (`1.35R`), breakeven/Kalman trail, SL, and `time_stop`.
- **Cost Assumptions:** `CONFIGURED_SPREAD_COMMISSION_SLIPPAGE_PROXY` from `whitelist.json` `cost_parameters`.
- **Status:** **NOT** deployed to production; frozen for prospective forward testing only.
