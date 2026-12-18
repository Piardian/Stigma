# Phase 2 OU Screening Report (Train + Validation only, 1.0× cost)

Pre-registration: `reports/phase2_preregistration.md`. Raw: `reports/phase2_screening_results.json`, trades in `reports/phase2_artifacts/`. OOS bars were not loaded in this stage.

| Arm | Train trades | Train net R | Train PF | Val trades | Val net R | Val PF | Gate verdict |
|---|---|---|---|---|---|---|---|
| NAS100 M15 OU Autonomous | 204 | -14.72 | 0.872 | 63 | +4.37 | 1.144 | REJECTED (train PnL ≤ 0, PF < 1.05) |
| NAS100 M15 OU EMA200_Direction | 85 | -2.45 | 0.944 | 31 | +5.53 | 1.390 | REJECTED (train PnL ≤ 0, PF < 1.05) |
| USDJPY H1 OU Autonomous | 24 | +11.40 | 3.58 | 1 | +0.52 | inf | INCONCLUSIVE (val trades 1 < 4) |
| USDJPY H1 OU EMA200_Direction | 16 | +6.68 | 3.48 | 1 | +0.52 | inf | INCONCLUSIVE (val trades 1 < 4) |
| BTCUSDT H1 OU Autonomous | 37 | -5.84 | 0.71 | 22 | -9.89 | 0.33 | REJECTED (negative in both) |
| BTCUSDT H1 OU EMA200_Direction | 15 | -1.89 | 0.77 | 9 | -4.75 | 0.30 | REJECTED (negative in both) |

**Locked candidates: none.**

## Notes
- NAS100: positive Validation after negative Train is not a consistent edge; selection was locked by the pre-set rule (both splits must pass), so it is not promoted.
- USDJPY H1: the Train PF of ~3.5 comes from only 16–24 trades and the Validation window produced a single trade. This is a sample-size problem (strict OU gating on H1), not evidence for or against an edge. No threshold was relaxed to create trades.
- BTCUSDT H1: negative at 1.0× cost in both Train and Validation (the 1.0× cost is already below realistic taker fees), so higher cost scenarios could only look worse.
- The EMA200 arm reduces trade count in each case; it did not rescue any arm.
