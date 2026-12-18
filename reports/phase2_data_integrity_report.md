# Phase 2 Data Integrity Report

Offline snapshots copied byte-for-byte into `data/frozen_phase2/` (SHA-256 recorded; source hash equals frozen hash).
No bars were filled, resampled or altered. Gaps are reported, not repaired.

| Dataset | Bars | Start | End | Dups | Monotonic | Gaps>1 bar | Gaps>4d | Missing bars | Bad geometry | NaN |
|---|---|---|---|---|---|---|---|---|---|---|
| NAS100_M15 | 99000 | 2022-09-26 13:00:00+00:00 | 2026-12-04 23:45:00+00:00 | 0 | True | 1092 | 0 | 47924 | 0 | 0 |
| USDJPY_H1 | 24751 | 2022-12-15 09:00:00+00:00 | 2026-12-04 23:00:00+00:00 | 0 | True | 213 | 0 | 10064 | 0 | 0 |
| BTCUSDT_H1 | 60593 | 2020-01-01 00:00:00+00:00 | 2026-11-30 23:00:00+00:00 | 0 | True | 14 | 0 | 31 | 0 | 0 |

## Hashes

- `NAS100_M15`: `ea23100f4a29873f0ae36a148053a9a5bd7e4fd0ce5fa82e28f8e9cce4fbed39` (source identical: True); origin: MT5 export (Pragma evolution_lab data_cache_p2c)
- `USDJPY_H1`: `a89af961e69923eae25a3b5fce58ac1a834dfc77cb89c35e66dc2edc4229e4ae` (source identical: True); origin: Pragma evolution_lab data_cache_p2c
- `BTCUSDT_H1`: `4328f68194c5d80dfe63b6bf9c69c305611c77b65431cb30605a23f9f59f32c4` (source identical: True); origin: Binance spot klines (Pragma evolution_lab data_cache_p2d)

## Caveats

- Origin of NAS100/USDJPY files is a project cache of MT5 exports; the broker, timezone offset of the server and per-bar spread history cannot be re-verified offline. Index timestamps are labelled UTC by the cache.
- FX/index gaps are mostly weekends/holidays; large gaps are listed in the manifest.
- Crypto H1 is Binance spot; costs in Phase 2 are modelled, not measured.