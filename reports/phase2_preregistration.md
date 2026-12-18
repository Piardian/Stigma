# Phase 2 Pre-Registration (locked before any Phase 2 backtest was run)

Written before executing any Phase 2 backtest. No Phase 2 result had been seen at the time of writing.
Config hash (`configs/research.json`, effective, no env overrides): `59e7cb6361e029d33ab497c4d761ee98f0e71a4d45b181732af691af48e4cf7a`
Code base: branch `phase1/research-integrity-isolation`, base `ededc63870f0ee03e6c2210673384d178079c1b1` plus uncommitted Phase 1 edits.
Data: `reports/phase2_data_manifest.json` (SHA-256 of frozen snapshots).

## Arms (6, independent)
| # | Symbol | TF | Mode | Macro arm | Priority |
|---|---|---|---|---|---|
| 1 | NAS100 | M15 | OU_ONLY | Autonomous | 1 |
| 2 | NAS100 | M15 | OU_ONLY | EMA200_Direction | 1 |
| 3 | USDJPY | H1 | OU_ONLY | Autonomous | 1 |
| 4 | USDJPY | H1 | OU_ONLY | EMA200_Direction | 1 |
| 5 | BTCUSDT | H1 | OU_ONLY | Autonomous | 2 |
| 6 | BTCUSDT | H1 | OU_ONLY | EMA200_Direction | 2 |

Excluded: External_Begonya_Macro variants; USDJPY M15 MOM_ONLY. `EMA200_Direction` is an internal price-derived trend filter, not external macro data.

## Strategy
Exactly the engine in `stigma.backtest_engine.backtest` / `stigma.decision.evaluate_closed_bar` with all thresholds from `configs/research.json` (no tuning): Hurst/variance-ratio regime gate, OU half-life 2–40, z extreme 2.20 / turn 2.05, stop 1.4×ATR, TP1 1.15R (50%), TP2 2.0R, dynamic time-stop per timeframe (M15: ×3, 16–48 bars; H1: ×2, 6–24 bars), hold extension ×2 when TP1 hit or floating ≥ 0.5R, SL cooldown 4 bars, entry at next bar open, OHLC bar simulation (stop first when ambiguous). Session: NAS100/USDJPY `mt5` rules, BTCUSDT `binance` rules. Position sizing: 1% risk, only used for PnL scale; all inference is in R units. No parameter is searched; the only "selection" is the pre-set Train/Validation gate below.

## Costs (round-trip, price units, from `scripts/build_full_universe.py` COSTS table)
`cost = spread + commission + slippage`: NAS100 4.0, USDJPY 0.020, BTCUSDT 55.0. Scenarios 1.0×, 1.5×, 2.0×. Costs enter both decisions (risk/cost and net-RR vetoes) and PnL. These are modelled, not broker-measured fills; BTC cost at 1.0× is below a 0.1%/side taker fee at most prices, so the 2.0× scenario is the more realistic BTC case.

## Splits (chronological by bar count 60/20/20; `walk_forward.train_ratio/val_ratio/oos_ratio`)
| Dataset | Train end | Val | OOS start | Last bar |
|---|---|---|---|---|
| NAS100 M15 | 2025-04-03 06:30 | to 2026-02-05 06:45 | 2026-02-05 07:00 | 2026-12-04 23:45 |
| USDJPY H1 | 2025-05-05 10:00 | to 2026-02-19 16:00 | 2026-02-19 17:00 | 2026-12-04 23:00 |
| BTCUSDT H1 | 2024-02-25 01:00 | to 2025-07-14 00:00 | 2025-07-14 01:00 | 2026-11-30 23:00 |
Trades are assigned to a split by entry time. Decisions are causal (no future bars).

## Procedure
1. Stage 1 (screening): backtest only on bars up to end of Validation at 1.0× cost. OOS bars are not loaded. Apply gate `select_walk_forward_candidate` (min trades Train M15 15 / H1 10, Val M15 6 / H1 4, PF ≥ 1.05 both, net PnL > 0 both, Val DD < 20% with 1R = 1% equity).
2. Lock: arms with `FORWARD_CANDIDATE` verdict are locked. The list is written to `reports/phase2_locked_candidates.json` before OOS data is touched.
3. Stage 2: locked arms only are run on the full series, once, at 1.0×, 1.5×, 2.0×. OOS is evaluated once; no re-selection.
4. Arms not locked get status without OOS evaluation (OOS deliberately not inspected).

## Metrics
Net expectancy (R/trade), PF (net R), win rate, trades, max drawdown (R), avg win / avg loss (R), gross and net PnL (R and currency at 1% risk), Sharpe (per-trade mean/sd × √trades-per-year), bootstrap 95% CI of expectancy (10,000 resamples, seed 20261209), year and volatility-tercile breakdown.

## Multiple testing
Family = 6 arms. One-sided bootstrap p-value for OOS expectancy > 0 (1.0×). Arms not evaluated on OOS get p = 1. Holm–Bonferroni correction at α = 0.05; Benjamini–Hochberg q also reported.

## Classification (fixed)
- `FAILED`: Train/Val gate rejected with sufficient trades, or OOS net expectancy ≤ 0 at 1.0×.
- `INCONCLUSIVE`: insufficient Train/Val trades, or OOS trades < 100 (30 trades is not accepted as success).
- `PROMISING`: locked, OOS expectancy > 0 at 1.0× but CI lower bound ≤ 0, or fails 1.5× cost, or Holm-adjusted p ≥ 0.05.
- `POSITIVE_EDGE_CANDIDATE`: OOS ≥ 100 trades, expectancy > 0 at 1.0× and 1.5×, bootstrap CI lower > 0 at 1.0×, PF ≥ 1.15, Holm-adjusted p < 0.05, at least half of calendar years with OOS trades positive.
- `CONFIRMED_POSITIVE_EDGE`: **not assignable in Phase 2.** These symbols/periods were seen in earlier Stigma research, so the OOS window is not clean independent proof; confirmation requires a forward, untouched sample.

## Known limitations declared up-front
Single historical OOS window; overlap of data with earlier Stigma research; fixed cost model; OHLC simulation, not broker fills; trade straddling split boundaries assigned by entry time.
