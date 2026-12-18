# STIGMA — Phase 1: Cost Model Validation & Strategy Mechanism Isolation Report

## 1. Cost Model Source Audit (`COST_MODEL_VERIFIED`)
- **Formula (`stigma/position_engine.py:L9-L45`):** `net = gross - cost_price`, `gross_r = gross / initial_risk`, `net_r = net / initial_risk`, `net_pnl = net * units`.
- **Deduction:** Applied **once** per trade (no double counting).
- **Nature of Cost:** `cost_proxy_price` is a **configured proxy** (`spread + commission + slippage` from `whitelist.json`), **not** actual broker execution (`actual_broker_fill: false`, `actual_commission_usd: null`, `actual_swap_usd: null`).
- **176-Trade Impact:** Gross `+22.23R` -> Net `+0.73R` (`21.50R` cost drag, consuming **96.7%** of gross R).

## 2. Mechanism Isolation (`MECHANISM_IDENTIFIED`, `INSUFFICIENT_EVIDENCE`)
- **157/176 trades (`schema_version=1`)** lack `strategy_mode` (`UNKNOWN_SCHEMA_V1`: `+1.63R` net).
- **19/176 trades (`schema_version=2`)** are labeled:
  - `OU_MEAN_REVERSION` (`OU_ONLY`): `7` trades, `+3.09R` net, `+0.4414R/trade` (`INSUFFICIENT_SAMPLE`).
  - `KALMAN_MOMENTUM` (`MOM_ONLY`): `12` trades, `-3.99R` net, `-0.3325R/trade` (`INSUFFICIENT_SAMPLE`).

## 3. Frozen Hypothesis & Protocol
- **Frozen Hypothesis:** `HYP-STIGMA-OU-H1-001` (`OU_ONLY` on `H1`, `Autonomous` macro mode) — documented in `FROZEN_RESEARCH_HYPOTHESIS.md` with prospective protocol in `FORWARD_TEST_PROTOCOL.md` (`N >= 30`, `60` days, `MaxDD <= 15R`).
