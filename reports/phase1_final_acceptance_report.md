# Phase 1 Final Acceptance Report

Worktree: `stigma-phase1`, branch `phase1/research-integrity-isolation`, base `ededc63870f0ee03e6c2210673384d178079c1b1`.
Main repo (`StigmaProject`) is still at the same HEAD and was not modified by this work.

## Findings from the independent audit and their status

| Finding | Fix | Status |
|---|---|---|
| Leaked historical whitelist allowed by default scanner | `DEFAULT_SCANNER_ALLOWED_STATUSES = {CONFIRMED_POSITIVE_EDGE, FORWARD_CANDIDATE}` (`stigma/walk_forward.py`) | FIXED |
| Bare dict auto-promoted to FORWARD_CANDIDATE | fails closed to `DISCOVERY_CANDIDATE`; old fixtures now opt in explicitly | FIXED |
| USDJPY M15 MOM_ONLY runnable | now `HISTORICAL_WHITELIST_LEAKED_OOS` in `scripts/build_full_universe.py` / `reports/whitelist.json`; not run by default | FIXED |
| Runnable strategy count not reported | `SCANNER_RUNNABLE count=… strategy_ids=…` logged on every scan (`run_pipeline.py`) | FIXED |
| Macro naive timestamp treated as UTC | `parse_utc_timestamp` rejects naive values unless `naive_tz` declared; verified Begonya payloads use `Europe/Istanbul`; bar times declared UTC explicitly (`stigma/macro_gate.py`) | FIXED |
| Config drift in `position_engine` | `trail_atr_multiple`, `extend_hold_floating_r`, `extend_hold_multiplier` read from config | FIXED |
| Tracker env overrides outside hash | `SL_COOLDOWN_BARS`, `MAX_SAME_CURRENCY_EXPOSURE`, `ENFORCE_CURRENCY_EXPOSURE_LIMIT` merged into effective config and `config_hash`; cache keyed on env | FIXED |
| Fuzzy 2-arg legacy position matching | removed; exact identity only (`_find_matching_legacy_call_key`) | FIXED |
| Global currency cap vs independent research | `risk.enforce_currency_exposure_limit` and `isolation_mode` in `scan_whitelisted_strategies` | FIXED |
| Risk-blocked signal logged as strategy failure | `BenchmarkRecorder.record_risk_blocked_signal` → `risk_blocked_signals.jsonl` (`RISK_LIMIT_BLOCKED_VALID_SIGNAL`) | FIXED |
| Missing explicit macro file falls back silently | explicit path never falls back (`snapshot_macro_gate`) | FIXED |
| `max_concurrent_positions`, `oos_ratio` unused | `max_concurrent_positions` validated to equal 1 (engine is single-position); `oos_ratio` validated in split sum and used by Phase 2 runner | FIXED (minimal) |

## Tests

Independently executed `python -m pytest -q`: **89 passed, 0 failed** (78 previous + 11 new in `tests/test_phase1_final.py`).
Two legacy tests in `tests/test_stigma_quant.py` were edited: scanner fixtures got `lifecycle_status='FORWARD_CANDIDATE'` and tracker lookups now pass the full identity (`timeframe`/`macro_mode`). They were not removed or weakened.

## Remaining limitations

- `macro_gate_history.jsonl` was restored from the main repo working copy.
- No external-macro (Begonya) research was run; timestamps of historical Begonya payloads rely on the verified `Europe/Istanbul` assumption.
- `CONFIRMED_POSITIVE_EDGE: NONE`.

## Decision: **CONDITIONALLY_ACCEPTED**
No critical open issue; kept conditional because live-path scanner behaviour with MT5/Binance feeds was verified only with mocks (live connections are forbidden here).
