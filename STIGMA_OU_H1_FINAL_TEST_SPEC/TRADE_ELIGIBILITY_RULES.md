# Trade Eligibility Rules (`HYP-STIGMA-OU-H1-001`)

A trade is included in the prospective forward test sample **only if ALL** of the following hold:
1. `hypothesis_id == "HYP-STIGMA-OU-H1-001"`
2. `strategy_mode == "OU_ONLY"`
3. `tf == "H1"`
4. `macro_mode == "Autonomous"` (`macro_bias == 0`)
5. `schema_version == 2`
6. `entry_time` is strictly **after** the official test start timestamp (`prospective only`).
7. Trade is **closed** (`exit_time` and `exit_reason` recorded in `performance_tracker.json`).

All `schema_version=1` trades, non-`H1` trades, `MOM_ONLY` trades, and `Begonya_Macro` trades are strictly excluded.
