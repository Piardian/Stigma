# Cost Model Limitations (`ACTUAL_EXECUTION_COST_UNVERIFIED`)

- All Shadow Mode trades use `cost_basis = "CONFIGURED_SPREAD_COMMISSION_SLIPPAGE_PROXY"` with `actual_broker_fill = false`, `actual_commission_usd = null`, and `actual_swap_usd = null`.
- Proxy costs are deducted once per trade (`net = gross - cost_price`), but they do **not** reflect live broker slippage, variable spread widening, or overnight swap/funding fees.
- Therefore, proxy results must be reported separately and tagged **`ACTUAL_EXECUTION_COST_UNVERIFIED`**.
