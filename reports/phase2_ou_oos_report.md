# Phase 2 OU OOS Report

Per the pre-registration, only arms locked by the Train/Validation gate may be evaluated on OOS. **No arm was locked** (see `phase2_ou_screening_report.md`, `phase2_locked_candidates.json` = `{"locked": []}`).

Therefore:
- OOS data (last 20% of each dataset) was **never evaluated** for any arm. It remains untouched and can still serve as an independent test for a future pre-registered hypothesis.
- 1.0× / 1.5× / 2.0× cost stress and bootstrap CIs on OOS were **not run** (nothing to stress). Train/Val bootstrap CIs are not used for decisions.
- Multiple-testing correction: family of 6 arms, none evaluated on OOS ⇒ p = 1 for all; Holm and BH adjusted p = 1.

| Arm | OOS trades | OOS expectancy | Status basis |
|---|---|---|---|
| all 6 arms | not evaluated | n/a | not locked |

Stating "no OOS result" is the correct outcome here; it is not a failure to run.
