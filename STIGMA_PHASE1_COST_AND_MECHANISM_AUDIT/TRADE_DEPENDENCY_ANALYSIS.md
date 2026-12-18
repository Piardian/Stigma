# Trade Dependency & Selection Bias Analysis

- **Same `(symbol, tf, exit_time)` clusters:** `0` (no exact duplicate exit timestamps for the same symbol/timeframe).
- **Schema Fragmentation:** 157/176 trades (`89.2%`) are `schema_version=1` without `strategy_mode` or `signal_id`, preventing mechanism-level attribution for historical Shadow trades.
- **Universe & Selection Bias:** The 68-entry `whitelist.json` includes 52 zero-OOS-trade and 59 non-positive-OOS-PnL configurations. Evaluating 65 fragmented groups in Shadow Mode (avg 2.7 trades/group) creates severe multiple-testing and post-hoc selection risk.
- **Statistical Independence:** Even under i.i.d. assumptions, the 176-trade 95% Bootstrap CI for `net_r` is `[-0.1448, +0.1494]`, which straddles zero.
