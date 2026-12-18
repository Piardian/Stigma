# Final Preflight Report — `HYP-STIGMA-OU-H1-001`

1. **TP1 / TP2 Consistency:** Verified in [quant_engine.py](file:///C:/Users/piard/Desktop/StigmaProject/stigma/quant_engine.py#L460-L477) (`TP1 = 1.15R`, `TP2 = 2.0R`) and [position_engine.py](file:///C:/Users/piard/Desktop/StigmaProject/stigma/position_engine.py#L27) (`50%` partial close).
2. **Risk Budget:** `TARGET_RISK_USD` is `NOT_SET` in environment; [run_pipeline.py](file:///C:/Users/piard/Desktop/StigmaProject/run_pipeline.py#L209) defaults to `10.0` USD.
3. **Symbol Universe:** All `24` `H1` `OU_ONLY` `Autonomous` symbols are present in `reports/live_positions.cursors.json`.
4. **Isolation Check (`BLOCKED`):** [run_pipeline.py](file:///C:/Users/piard/Desktop/StigmaProject/run_pipeline.py#L460) hardcodes `watcher.log` (and shares `performance_tracker.json` / `live_positions.json` with `PID 18708`). Launching a second isolated process without modifying `run_pipeline.py` is **not possible**.
