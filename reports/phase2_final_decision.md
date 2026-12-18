# Phase 2 Final Decision

`CONFIRMED_POSITIVE_EDGE: NONE` — no positive edge was found.

| Arm | Status | Reason |
|---|---|---|
| NAS100 M15 OU Autonomous | FAILED | Train net R −14.7, PF 0.87 over 204 trades; Val positive but gate requires both |
| NAS100 M15 OU EMA200_Direction | FAILED | Train net R −2.5, PF 0.94 |
| USDJPY H1 OU Autonomous | INCONCLUSIVE | Val has 1 trade; Train 24 trades PF 3.6 is too small to infer |
| USDJPY H1 OU EMA200_Direction | INCONCLUSIVE | Val has 1 trade; Train 16 trades |
| BTCUSDT H1 OU Autonomous | FAILED | Negative Train and Val (PF 0.71 / 0.33) |
| BTCUSDT H1 OU EMA200_Direction | FAILED | Negative Train and Val (PF 0.77 / 0.30) |

- Promising: none. Positive-edge candidates: none. Cost robustness: no arm reached cost stress; BTC and NAS100-Autonomous already lose at 1.0× in Train.
- OOS: untouched for all arms (no clean-OOS evidence, positive or negative).
- No parameters were tuned, no thresholds relaxed, no result re-selected.

## What this does and does not say
Fixed Phase 1 thresholds with the modelled cost table show no post-cost expectancy for OU on these symbols in the Train/Validation periods. It does not prove OU cannot work: USDJPY H1 is simply untestable at this trade frequency (about 25–40 trades in 4 years), and other parameterisations were deliberately not searched.

## Next steps that stay honest
1. USDJPY H1: a new pre-registered hypothesis that increases sample size (e.g. other FX pairs on H1 with the same unmodified rules, or a longer history) before spending OOS.
2. Measure real spread/commission for NAS100/BTC before any further cost claims.
3. Any future winner needs a forward paper sample; the current OOS windows overlap data seen in earlier Stigma research.
