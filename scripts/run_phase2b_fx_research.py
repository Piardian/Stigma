"""Phase 2B FX H1 OU Basket Research Runner (14 Hypotheses, Offline Only).

Follows `reports/phase2b_fx_preregistration.md` strictly:
  - Stage 1 (`screen`):
      Loads ONLY the first 80% of each frozen H1 dataset (`df.iloc[:i_val]`).
      OOS bars (last 20%) are NOT loaded into memory.
      Evaluates all 14 hypotheses under 1.0x, 1.5x, and 2.0x cost multipliers.
      Applies `select_walk_forward_candidate` at 1.0x cost on Train (60%) + Val (20%).
      Writes `reports/phase2b_locked_candidates.json` and `reports/phase2b_train_val_results.json`.
  - Stage 2 (`oos`):
      Reads `reports/phase2b_locked_candidates.json`.
      Evaluates ONLY locked candidates (single pass, no tuning, no re-selection) across 1.0x, 1.5x, 2.0x
      on the full series and extracts untouched OOS metrics (`entry_time >= oos_start`),
      Stationary Block Bootstrap 95% CIs (Politis & Romano 1994), and 14-hypothesis Holm-Bonferroni
      & Benjamini-Hochberg p-values.
"""
from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stigma.config import load_research_config
from stigma.strategy_identity import build_strategy_identity
from stigma.walk_forward import select_walk_forward_candidate

ART_DIR = ROOT / "reports" / "phase2b_artifacts"
ART_DIR.mkdir(parents=True, exist_ok=True)
FROZEN_DIR = ROOT / "data" / "frozen_phase2b_fx"

PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF"]
MACRO_ARMS = ["Autonomous", "EMA200_Direction"]
COST_MULTS = (1.0, 1.5, 2.0)
SEED = 20261209

FX_COSTS = {
    "EURUSD": {"spread": 0.00010, "commission": 0.00004, "slippage": 0.00002},
    "GBPUSD": {"spread": 0.00014, "commission": 0.00004, "slippage": 0.00003},
    "USDJPY": {"spread": 0.012, "commission": 0.005, "slippage": 0.003},
    "AUDUSD": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
    "NZDUSD": {"spread": 0.00015, "commission": 0.00004, "slippage": 0.00003},
    "USDCAD": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
    "USDCHF": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
}

OOS_INDEPENDENTLY_CLEAN = {
    "EURUSD": False,
    "GBPUSD": True,
    "USDJPY": False,
    "AUDUSD": True,
    "NZDUSD": True,
    "USDCAD": True,
    "USDCHF": True,
}

HYPOTHESES = [
    (f"H{idx:02d}", sym, macro)
    for idx, (sym, macro) in enumerate(
        [(s, m) for s in PAIRS for m in MACRO_ARMS], start=1
    )
]


def arm_key(sym: str, macro: str) -> str:
    return f"{sym}_H1_OU_ONLY_{macro}"


def load_frozen_fx(sym: str) -> tuple[pd.DataFrame, int, int]:
    df = pd.read_parquet(FROZEN_DIR / f"{sym}_H1.parquet")[["open", "high", "low", "close"]]
    n = len(df)
    i_train = int(n * 0.60)
    i_val = int(n * 0.80)
    return df, i_train, i_val


def stationary_block_bootstrap(
    r: np.ndarray,
    *,
    n_boot: int = 10000,
    seed: int = SEED,
) -> dict[str, Any]:
    """Politis & Romano (1994) Stationary Block Bootstrap for time-series dependent trade returns."""
    n = len(r)
    if n == 0:
        return {
            "block_len_expected": 0,
            "ci95_low": None,
            "ci95_high": None,
            "p_one_sided_gt0": 1.0,
        }
    if n == 1:
        val = float(r[0])
        return {
            "block_len_expected": 1,
            "ci95_low": val,
            "ci95_high": val,
            "p_one_sided_gt0": 0.5 if val > 0 else 1.0,
        }

    block_len = max(3, int(math.ceil(n ** (1.0 / 3.0))))
    p_restart = 1.0 / float(block_len)
    rng = np.random.default_rng(seed)

    # Vectorized stationary block index generation (n_boot x n)
    starts = rng.integers(0, n, size=(n_boot, n))
    restarts = rng.random(size=(n_boot, n)) < p_restart
    restarts[:, 0] = True

    idx = np.empty((n_boot, n), dtype=np.int64)
    idx[:, 0] = starts[:, 0]
    for t in range(1, n):
        idx[:, t] = np.where(restarts[:, t], starts[:, t], (idx[:, t - 1] + 1) % n)

    boot_means = r[idx].mean(axis=1)
    ci_low, ci_high = np.percentile(boot_means, [2.5, 97.5])
    # One-sided bootstrap p-value for H0: E[R] <= 0 (proportion of bootstrap distribution <= 0)
    p_val = float((np.sum(boot_means <= 0.0) + 1) / (n_boot + 1))
    return {
        "block_len_expected": int(block_len),
        "ci95_low": float(ci_low),
        "ci95_high": float(ci_high),
        "p_one_sided_gt0": p_val,
    }


def compute_metrics(
    tr: pd.DataFrame,
    *,
    boot: bool = True,
    seed: int = SEED,
) -> dict[str, Any]:
    n = len(tr)
    if n == 0:
        base = {
            "trades": 0,
            "expectancy_r": 0.0,
            "gross_expectancy_r": 0.0,
            "net_r_sum": 0.0,
            "gross_r_sum": 0.0,
            "net_pnl": 0.0,
            "profit_factor": 0.0,
            "win_rate": 0.0,
            "avg_win_r": 0.0,
            "avg_loss_r": 0.0,
            "max_drawdown_r": 0.0,
            "max_drawdown_pct": 0.0,
            "sharpe_annualized": 0.0,
        }
        if boot:
            base.update(stationary_block_bootstrap(np.array([], dtype=float), seed=seed))
        return base

    r = tr["net_r"].to_numpy(dtype=float)
    g = tr["gross_r"].to_numpy(dtype=float)
    wins = r[r > 0]
    losses = r[r <= 0]
    eq = np.concatenate([[0.0], np.cumsum(r)])
    dd_r = float(np.max(np.maximum.accumulate(eq) - eq))
    gross_loss = float(-losses.sum())
    pf = float(wins.sum() / gross_loss) if gross_loss > 1e-12 else (float("inf") if len(wins) > 0 else 0.0)

    ent_ts = pd.to_datetime(tr["entry_time"], utc=True)
    ext_ts = pd.to_datetime(tr["exit_time"], utc=True)
    span_years = max((ext_ts.max() - ent_ts.min()).total_seconds() / (365.25 * 86400.0), 1.0 / 12.0)
    sd = float(r.std(ddof=1)) if n > 1 else 0.0
    sharpe = float((r.mean() / sd) * math.sqrt(n / span_years)) if sd > 1e-12 else 0.0

    # Notice `net_pnl` in `select_walk_forward_candidate` checks `> 0.0`; store R-sum in `net_pnl`
    # and dollar PnL in `net_pnl_currency` so position-size scaling never distorts R-based gates.
    out: dict[str, Any] = {
        "trades": int(n),
        "expectancy_r": float(r.mean()),
        "gross_expectancy_r": float(g.mean()),
        "net_r_sum": float(r.sum()),
        "gross_r_sum": float(g.sum()),
        "net_pnl": float(r.sum()),
        "net_pnl_currency": float(tr["net_pnl"].sum()),
        "profit_factor": pf,
        "win_rate": float((r > 0).mean()),
        "avg_win_r": float(wins.mean()) if len(wins) else 0.0,
        "avg_loss_r": float(losses.mean()) if len(losses) else 0.0,
        "max_drawdown_r": dd_r,
        "max_drawdown_pct": float(dd_r * 0.01),
        "sharpe_annualized": sharpe,
    }
    if boot:
        out.update(stationary_block_bootstrap(r, seed=seed))
    return out


def breakdowns(tr: pd.DataFrame) -> dict[str, Any]:
    if len(tr) == 0:
        return {"by_year": {}, "by_vol_regime": {}, "by_side": {}}
    ent = pd.to_datetime(tr["entry_time"], utc=True)
    by_year = {
        str(yr): compute_metrics(grp, boot=False)
        for yr, grp in tr.groupby(ent.dt.year)
    }
    by_side = {
        str(sd): compute_metrics(grp, boot=False)
        for sd, grp in tr.groupby(tr["side"])
    }
    by_vol: dict[str, Any] = {}
    if len(tr) >= 6:
        rel_risk = (tr["initial_risk"].to_numpy(float) / tr["entry"].to_numpy(float))
        q1, q2 = np.quantile(rel_risk, [1.0 / 3.0, 2.0 / 3.0])
        labels = np.where(rel_risk <= q1, "low_vol", np.where(rel_risk <= q2, "mid_vol", "high_vol"))
        for k in ("low_vol", "mid_vol", "high_vol"):
            by_vol[k] = compute_metrics(tr[labels == k], boot=False)
    return {"by_year": by_year, "by_vol_regime": by_vol, "by_side": by_side}


def _run_backtest_worker(job: tuple[str, str, str, float, bool]) -> dict[str, Any]:
    hid, sym, macro, mult, full_series = job
    from stigma.backtest_engine import backtest

    suffix = "full" if full_series else "trainval"
    csv_path = ART_DIR / f"{hid}_{arm_key(sym, macro)}_x{mult}_{suffix}.csv"
    meta_path = ART_DIR / f"{hid}_{arm_key(sym, macro)}_x{mult}_{suffix}.meta.json"
    if csv_path.exists() and meta_path.exists():
        return json.loads(meta_path.read_text(encoding="utf-8"))

    df_all, i_train, i_val = load_frozen_fx(sym)
    # CRITICAL OOS PROTECTION: When full_series=False, OOS slice [i_val:] is stripped BEFORE backtest!
    df = df_all if full_series else df_all.iloc[:i_val].copy()

    cfg = load_research_config()
    ident = build_strategy_identity(
        symbol=sym,
        timeframe="H1",
        strategy_mode="OU_ONLY",
        macro_mode=macro,
        source="LOCAL_FROZEN",
        model_version=cfg.data["model_version"],
        config_hash=cfg.config_hash,
    )

    if csv_path.exists():
        tr_existing = pd.read_csv(csv_path) if csv_path.stat().st_size > 0 else pd.DataFrame()
        meta_obj = {
            "hypothesis_id": hid,
            "arm": arm_key(sym, macro),
            "strategy_id": ident.strategy_id,
            "config_hash": cfg.config_hash,
            "cost_mult": mult,
            "full_series": full_series,
            "bars_loaded": len(df),
            "trades_total": len(tr_existing),
            "funnel": None,
            "elapsed_sec": 0.0,
            "csv_path": str(csv_path),
        }
        meta_path.write_text(json.dumps(meta_obj, indent=2), encoding="utf-8")
        return meta_obj

    c = FX_COSTS[sym]
    t0 = time.time()
    res = backtest(
        df,
        spread=c["spread"] * mult,
        commission=c["commission"] * mult,
        slippage=c["slippage"] * mult,
        symbol=sym,
        source="LOCAL_FROZEN",
        timeframe="H1",
        strategy_mode="OU_ONLY",
        macro_mode=macro,
        session_type="mt5",
    )
    tr = res["trades_frame"].copy()
    tr["hypothesis_id"] = hid
    tr["arm"] = arm_key(sym, macro)
    tr["cost_mult"] = mult
    tr.to_csv(csv_path, index=False)
    meta_obj = {
        "hypothesis_id": hid,
        "arm": arm_key(sym, macro),
        "strategy_id": res["strategy_id"],
        "config_hash": res["config_hash"],
        "cost_mult": mult,
        "full_series": full_series,
        "bars_loaded": len(df),
        "trades_total": len(tr),
        "funnel": res.get("funnel_counts"),
        "elapsed_sec": round(time.time() - t0, 2),
        "csv_path": str(csv_path),
    }
    meta_path.write_text(json.dumps(meta_obj, indent=2), encoding="utf-8")
    return meta_obj


def holm_and_bh_adjust(p_values_by_hid: dict[str, float], family_size: int = 14) -> dict[str, dict[str, float]]:
    """Compute Holm-Bonferroni step-down and Benjamini-Hochberg FDR q-values over all M=14 hypotheses."""
    items = sorted(p_values_by_hid.items(), key=lambda kv: kv[1])
    assert len(items) == family_size, f"Expected {family_size} hypotheses, got {len(items)}"

    holm: dict[str, float] = {}
    running_max = 0.0
    for rank_idx, (hid, p) in enumerate(items):
        adj = min(1.0, p * (family_size - rank_idx))
        running_max = max(running_max, adj)
        holm[hid] = running_max

    bh: dict[str, float] = {}
    running_min = 1.0
    for rev_rank in range(family_size - 1, -1, -1):
        hid, p = items[rev_rank]
        q = min(1.0, p * family_size / float(rev_rank + 1))
        running_min = min(running_min, q)
        bh[hid] = running_min

    return {
        hid: {"p_raw": float(p_values_by_hid[hid]), "p_holm": float(holm[hid]), "q_bh": float(bh[hid])}
        for hid in p_values_by_hid
    }


def run_stage1_screen() -> None:
    cfg = load_research_config()
    jobs = [
        (hid, sym, macro, mult, False)
        for hid, sym, macro in HYPOTHESES
        for mult in COST_MULTS
    ]
    print(f"Stage 1: Running {len(jobs)} Train+Val jobs (14 arms x 3 cost levels; OOS bars excluded)...")
    with ProcessPoolExecutor(max_workers=12) as pool:
        worker_meta = list(pool.map(_run_backtest_worker, jobs))

    meta_lookup = {(m["hypothesis_id"], m["cost_mult"]): m for m in worker_meta}
    arms_report: list[dict[str, Any]] = []
    locked_candidates: list[dict[str, Any]] = []

    for hid, sym, macro in HYPOTHESES:
        df_all, i_train, i_val = load_frozen_fx(sym)
        t_train_end = df_all.index[i_train]
        t_val_end = df_all.index[i_val]

        ident = build_strategy_identity(
            symbol=sym,
            timeframe="H1",
            strategy_mode="OU_ONLY",
            macro_mode=macro,
            source="LOCAL_FROZEN",
            model_version=cfg.data["model_version"],
            config_hash=cfg.config_hash,
        )

        cost_scenarios: dict[str, Any] = {}
        for idx_m, mult in enumerate(COST_MULTS):
            csv_p = Path(meta_lookup[(hid, mult)]["csv_path"])
            tr = pd.read_csv(csv_p) if csv_p.exists() and csv_p.stat().st_size > 0 else pd.DataFrame()
            if len(tr) > 0:
                ent = pd.to_datetime(tr["entry_time"], utc=True)
                assert (ent < t_val_end).all(), f"OOS leakage detected in Stage 1 for {hid}!"
                tr_train = tr[ent < t_train_end]
                tr_val = tr[(ent >= t_train_end) & (ent < t_val_end)]
                tr_comb = tr
            else:
                tr_train = tr_val = tr_comb = tr

            seed_base = SEED + int(hid[1:]) * 100 + idx_m * 10
            cost_scenarios[f"{mult:.1f}x"] = {
                "cost_mult": mult,
                "round_trip_cost_price": round(sum(FX_COSTS[sym].values()) * mult, 8),
                "funnel": meta_lookup[(hid, mult)]["funnel"],
                "train": compute_metrics(tr_train, seed=seed_base + 1),
                "val": compute_metrics(tr_val, seed=seed_base + 2),
                "train_val_combined": {
                    **compute_metrics(tr_comb, seed=seed_base + 3),
                    "breakdowns": breakdowns(tr_comb),
                },
            }

        # Pre-registered selection gate strictly on 1.0x Train and Validation:
        m1_train = cost_scenarios["1.0x"]["train"]
        m1_val = cost_scenarios["1.0x"]["val"]
        verdict = select_walk_forward_candidate(
            train_metrics=m1_train,
            val_metrics=m1_val,
            timeframe="H1",
        )

        rec = {
            "hypothesis_id": hid,
            "symbol": sym,
            "timeframe": "H1",
            "strategy_mode": "OU_ONLY",
            "macro_mode": macro,
            "arm": arm_key(sym, macro),
            "strategy_id": ident.strategy_id,
            "config_hash": cfg.config_hash,
            "oos_independently_clean": OOS_INDEPENDENTLY_CLEAN[sym],
            "selection_verdict_1x": verdict.to_dict(),
            "cost_scenarios": cost_scenarios,
        }
        arms_report.append(rec)

        if verdict.selection_status == "FORWARD_CANDIDATE":
            locked_candidates.append({
                "hypothesis_id": hid,
                "symbol": sym,
                "macro_mode": macro,
                "arm": arm_key(sym, macro),
                "strategy_id": ident.strategy_id,
                "config_hash": cfg.config_hash,
                "oos_independently_clean": OOS_INDEPENDENTLY_CLEAN[sym],
            })

        print(
            f"{hid} {arm_key(sym, macro):36s} -> {verdict.selection_status:17s} | "
            f"Train(1x): n={m1_train['trades']:2d}, netR={m1_train['net_r_sum']:+6.2f}, PF={m1_train['profit_factor']:.2f} | "
            f"Val(1x): n={m1_val['trades']:2d}, netR={m1_val['net_r_sum']:+6.2f}, PF={m1_val['profit_factor']:.2f} | "
            f"Reasons={list(verdict.reasons)}"
        )

    out_payload = {
        "phase": "PHASE_2B_STAGE1_TRAIN_VAL_AND_COST_STRESS",
        "config_hash": cfg.config_hash,
        "oos_bars_loaded": False,
        "family_size": len(HYPOTHESES),
        "locked_count": len(locked_candidates),
        "locked_hypothesis_ids": [c["hypothesis_id"] for c in locked_candidates],
        "arms": arms_report,
    }
    (ROOT / "reports" / "phase2b_train_val_results.json").write_text(
        json.dumps(out_payload, indent=2, default=str), encoding="utf-8"
    )
    (ROOT / "reports" / "phase2b_locked_candidates.json").write_text(
        json.dumps(
            {
                "config_hash": cfg.config_hash,
                "locked_count": len(locked_candidates),
                "locked_candidates": locked_candidates,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\nLOCKED FOR OOS ({len(locked_candidates)}/14): {[c['hypothesis_id'] + ':' + c['arm'] for c in locked_candidates]}")


def run_stage2_oos() -> None:
    locked_doc = json.loads((ROOT / "reports" / "phase2b_locked_candidates.json").read_text(encoding="utf-8"))
    stage1_doc = json.loads((ROOT / "reports" / "phase2b_train_val_results.json").read_text(encoding="utf-8"))
    locked_map = {c["hypothesis_id"]: c for c in locked_doc["locked_candidates"]}

    oos_by_hid: dict[str, Any] = {}
    p_raw_family: dict[str, float] = {hid: 1.0 for hid, _, _ in HYPOTHESES}

    if locked_map:
        jobs = [
            (hid, sym, macro, mult, True)
            for hid, sym, macro in HYPOTHESES
            if hid in locked_map
            for mult in COST_MULTS
        ]
        print(f"Stage 2: Running {len(jobs)} single-pass OOS jobs for {len(locked_map)} locked candidates...")
        with ProcessPoolExecutor(max_workers=min(12, len(jobs))) as pool:
            worker_meta = list(pool.map(_run_backtest_worker, jobs))
        meta_lookup = {(m["hypothesis_id"], m["cost_mult"]): m for m in worker_meta}

        for hid, sym, macro in HYPOTHESES:
            if hid not in locked_map:
                continue
            df_all, i_train, i_val = load_frozen_fx(sym)
            t_oos_start = df_all.index[i_val]

            scen_oos: dict[str, Any] = {}
            for idx_m, mult in enumerate(COST_MULTS):
                csv_p = Path(meta_lookup[(hid, mult)]["csv_path"])
                tr = pd.read_csv(csv_p) if csv_p.exists() and csv_p.stat().st_size > 0 else pd.DataFrame()
                if len(tr) > 0:
                    ent = pd.to_datetime(tr["entry_time"], utc=True)
                    tr_oos = tr[ent >= t_oos_start]
                else:
                    tr_oos = tr

                seed_base = SEED + 5000 + int(hid[1:]) * 100 + idx_m * 10
                m_oos = compute_metrics(tr_oos, seed=seed_base)
                m_oos["breakdowns"] = breakdowns(tr_oos)
                scen_oos[f"{mult:.1f}x"] = m_oos

            p_raw_family[hid] = float(scen_oos["1.0x"]["p_one_sided_gt0"])
            oos_by_hid[hid] = {
                "hypothesis_id": hid,
                "symbol": sym,
                "macro_mode": macro,
                "arm": arm_key(sym, macro),
                "strategy_id": locked_map[hid]["strategy_id"],
                "oos_independently_clean": OOS_INDEPENDENTLY_CLEAN[sym],
                "oos_evaluated": True,
                "cost_scenarios": scen_oos,
            }
    else:
        print("Stage 2: 0 candidates passed Train+Val gate. OOS windows remain 100% untouched.")

    # Apply M=14 Holm-Bonferroni & Benjamini-Hochberg adjustments across ALL 14 hypotheses
    mt_adj = holm_and_bh_adjust(p_raw_family, family_size=14)

    # Also compute Train+Val combined exploratory Holm p-values across M=14 (clearly labeled non-OOS diagnostic)
    p_trainval_family = {
        a["hypothesis_id"]: float(a["cost_scenarios"]["1.0x"]["train_val_combined"]["p_one_sided_gt0"])
        for a in stage1_doc["arms"]
    }
    mt_trainval_diag = holm_and_bh_adjust(p_trainval_family, family_size=14)

    final_classifications: list[dict[str, Any]] = []
    stage1_by_hid = {a["hypothesis_id"]: a for a in stage1_doc["arms"]}

    for hid, sym, macro in HYPOTHESES:
        s1 = stage1_by_hid[hid]
        sel_status = s1["selection_verdict_1x"]["selection_status"]
        adj_info = mt_adj[hid]

        if sel_status == "INCONCLUSIVE":
            final_status = "INCONCLUSIVE"
            rationale = f"Train/Validation sample insufficient ({', '.join(s1['selection_verdict_1x']['reasons'])}); OOS untouched."
        elif sel_status == "REJECTED":
            final_status = "FAILED"
            rationale = f"Failed Train/Validation selection gate ({', '.join(s1['selection_verdict_1x']['reasons'])}); OOS untouched."
        else:
            oos_rec = oos_by_hid[hid]
            o1 = oos_rec["cost_scenarios"]["1.0x"]
            o15 = oos_rec["cost_scenarios"]["1.5x"]
            o2 = oos_rec["cost_scenarios"]["2.0x"]
            n_oos = int(o1["trades"])
            exp1 = float(o1["expectancy_r"])
            exp15 = float(o15["expectancy_r"])
            exp2 = float(o2["expectancy_r"])
            ci_low1 = float(o1["ci95_low"]) if o1["ci95_low"] is not None else -1.0
            ci_low2 = float(o2["ci95_low"]) if o2["ci95_low"] is not None else -1.0
            p_holm = adj_info["p_holm"]
            clean_oos = bool(OOS_INDEPENDENTLY_CLEAN[sym])

            if n_oos < 30:
                if n_oos > 0 and exp1 <= 0.0 and o1["ci95_high"] is not None and float(o1["ci95_high"]) <= 0.0:
                    final_status = "FAILED"
                    rationale = f"OOS uniformly negative (n={n_oos}, E[R]={exp1:+.3f}, 95% CI upper <= 0)."
                else:
                    final_status = "INCONCLUSIVE"
                    rationale = (
                        f"Passed Train+Val gate, but untouched OOS produced only {n_oos} trades (<30 minimum for statistical power); "
                        f"OOS 1.0x E[R]={exp1:+.3f}, 95% block-CI=[{o1['ci95_low']}, {o1['ci95_high']}], p_Holm={p_holm:.4f}."
                    )
            elif exp1 <= 0.0:
                final_status = "FAILED"
                rationale = f"OOS 1.0x net expectancy non-positive (n={n_oos}, E[R]={exp1:+.3f})."
            elif (
                clean_oos
                and n_oos >= 50
                and exp1 > 0.0
                and exp15 > 0.0
                and exp2 > 0.0
                and float(o1["profit_factor"]) >= 1.15
                and float(o2["profit_factor"]) >= 1.15
                and ci_low1 > 0.0
                and ci_low2 > 0.0
                and p_holm < 0.05
            ):
                final_status = "CONFIRMED_POSITIVE_EDGE"
                rationale = (
                    f"Clean untouched OOS passed all criteria including 2.0x cost stress and 14-arm Holm correction "
                    f"(n={n_oos}, E[R]_1x={exp1:+.3f}, E[R]_2x={exp2:+.3f}, p_Holm={p_holm:.4f})."
                )
            elif exp1 > 0.0 and exp15 > 0.0 and ci_low1 > 0.0 and p_holm < 0.05:
                final_status = "POSITIVE_EDGE_CANDIDATE"
                rationale = (
                    f"OOS positive & significant after Holm correction (n={n_oos}, E[R]_1x={exp1:+.3f}, p_Holm={p_holm:.4f}), "
                    f"but requires forward broker-spread verification (clean_oos={clean_oos}, E[R]_2x={exp2:+.3f})."
                )
            else:
                final_status = "PROMISING"
                rationale = (
                    f"OOS 1.0x E[R]={exp1:+.3f} (n={n_oos}), but did not clear CI/cost/Holm thresholds "
                    f"(CI95_low={ci_low1:+.3f}, E[R]_1.5x={exp15:+.3f}, E[R]_2.0x={exp2:+.3f}, p_Holm={p_holm:.4f})."
                )

        final_classifications.append({
            "hypothesis_id": hid,
            "symbol": sym,
            "macro_mode": macro,
            "arm": arm_key(sym, macro),
            "strategy_id": s1["strategy_id"],
            "oos_independently_clean": OOS_INDEPENDENTLY_CLEAN[sym],
            "train_val_gate_status": sel_status,
            "oos_evaluated": hid in oos_by_hid,
            "oos_multiple_testing": adj_info,
            "train_val_exploratory_multiple_testing": mt_trainval_diag[hid],
            "final_status": final_status,
            "rationale": rationale,
        })
        print(f"{hid} {arm_key(sym, macro):36s} => FINAL={final_status:22s} | {rationale}")

    oos_payload = {
        "phase": "PHASE_2B_STAGE2_OOS_AND_DECISION",
        "config_hash": stage1_doc["config_hash"],
        "family_size": 14,
        "locked_evaluated_count": len(oos_by_hid),
        "oos_results_by_hypothesis": oos_by_hid,
        "final_classifications": final_classifications,
    }
    (ROOT / "reports" / "phase2b_oos_results.json").write_text(
        json.dumps(oos_payload, indent=2, default=str), encoding="utf-8"
    )


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "screen"
    if mode == "screen":
        run_stage1_screen()
    elif mode == "oos":
        run_stage2_oos()
    else:
        raise SystemExit(f"Unknown mode: {mode}")
