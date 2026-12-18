# GitHub & Local Synchronization Audit

- **Local Repository:** `C:\Users\piard\Desktop\StigmaProject`
- **Remote Repository:** `https://github.com/Piardian/Stigma` (`main` branch)
- **Local `HEAD` SHA:** `ededc63870f0ee03e6c2210673384d178079c1b1`
- **Remote `origin/main` SHA (verified via `gh api`):** `1feb60a1fa68c0a2f6500fbb3a00fe57607d3bff`
- **Sync Status:** Local `main` is **3 commits ahead** of `origin/main`:
  - `ededc63` `feat(risk): add persisted 4-bar SL cooldown across live tracker and backtest`
  - `cfa9fd3` `feat(risk): enforce max 2 same-direction currency exposure limit across active positions`
  - `dee6ca3` `feat(risk): extend time_stop 2x for TP1/+0.5R trades and exempt protected positions from weekend_close`
- **Note on `git ls-remote`:** Direct `git ls-remote origin main` failed with `schannel: SEC_E_UNTRUSTED_ROOT (0x80090325)`, whereas `gh api repos/Piardian/Stigma/branches/main` succeeded and confirmed `1feb60a1fa68c0a2f6500fbb3a00fe57607d3bff`.
- **Modified Tracked Files (11):** `benchmark/benchmark_records.json`, `benchmark/macro_gate_history.jsonl`, `benchmark/macro_records.json`, `benchmark/rejected_signals.jsonl`, `run_pipeline.py`, `stigma/benchmark_recorder.py`, `stigma/data/clock_alignment.py`, `stigma/data/mt5_data.py`, `stigma/execution_notifier.py`, `stigma/position_engine.py`, `stigma/quant_engine.py`.
- **Untracked Files (7):** `reports/performance_tracker.json.before_schema2_20261204T060400Z.json`, `reports/watcher.log.1` through `reports/watcher.log.5`, `reports/watcher.log.archive_20261204T073837`.
