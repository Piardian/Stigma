# Shadow Mode & Live Operational Status

- **Operational Status Classification:** `EVALUATOR_ACTIVE` (with `PROCESS_RUNNING` and `DATA_FEED_HEALTHY`)
- **Running Process:**
  - **PID:** `18708` (`python.exe`)
  - **Start Time:** `2026-12-09 00:58:15`
  - **Command Line:** `"C:\Users\piard\AppData\Local\Programs\Python\Python312\python.exe" "C:\Users\piard\Desktop\StigmaProject\run_pipeline.py" --scan-whitelist --watch --interval-sec 30`
- **Windows Task Scheduler:** No scheduled tasks matching `*stigma*` were found.
- **Data Feed & Evaluator Health:**
  - `reports/watcher.log` (23.37 MB) is actively updating (`2026-12-10 13:29:34`), fetching 350 bars from MT5 and Binance every 30s with no `ERROR`/`CRITICAL`/`Exception`/`Traceback` entries in the scanned log.
  - `reports/live_positions.cursors.json` tracks 66 symbol/timeframe cursors, last updated `2026-12-10 13:15:36` (latest bar timestamp `2026-12-10 10:00:00+00:00`).
- **Shadow Trades (`reports/performance_tracker.json` & `reports/live_positions.json`):**
  - Open Shadow positions (`live_positions.json`): `0` (`[]`, last written `2026-12-10 02:00:15`).
  - Closed Shadow trades (`performance_tracker.json`): `176` total (`86 TP`, `85 SL`, `5 BE`, `46 time_stop`), `win_rate = 48.9%`, `cumulative_gross_r = +22.225R`, `cumulative_net_r = +0.7424R`, `cumulative_net_pnl = +667.89`, last exit `2026-12-09 22:00:00+00:00`.
