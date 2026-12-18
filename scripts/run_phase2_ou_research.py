"""Phase 2 OU research runner (offline, pre-registered). See reports/phase2_preregistration.md.

  python scripts/run_phase2_ou_research.py screen   # Train/Val only, 1.0x cost, OOS bars never loaded
  python scripts/run_phase2_ou_research.py oos      # locked arms only, 1.0/1.5/2.0x, single pass
"""
from __future__ import annotations
import json, sys, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
ART = ROOT / "reports" / "phase2_artifacts"
ART.mkdir(parents=True, exist_ok=True)
COST = {"NAS100": 4.0, "USDJPY": 0.020, "BTCUSDT": 55.0}
SESSION = {"NAS100": "mt5", "USDJPY": "mt5", "BTCUSDT": "binance"}
DATA = {"NAS100": ("NAS100_M15", "M15"), "USDJPY": ("USDJPY_H1", "H1"), "BTCUSDT": ("BTCUSDT_H1", "H1")}
ARMS = [(s, m) for s in ("NAS100", "USDJPY", "BTCUSDT") for m in ("Autonomous", "EMA200_Direction")]
SEED = 20261209
BARS_PER_YEAR = {"M15": 96 * 252, "H1": 24 * 252}


def arm_id(sym, macro):
    return f"{sym}_{DATA[sym][1]}_OU_ONLY_{macro}"


def load(sym):
    name, tf = DATA[sym]
    d = pd.read_parquet(ROOT / "data" / "frozen_phase2" / f"{name}.parquet")[["open", "high", "low", "close"]]
    n = len(d)
    a, b = int(n * 0.6), int(n * 0.8)
    return d, a, b, tf


def run_job(job):
    sym, macro, mult, full = job
    from stigma.backtest_engine import backtest
    d, a, b, tf = load(sym)
    df = d if full else d.iloc[:b]
    t0 = time.time()
    r = backtest(df, spread=COST[sym] * mult, symbol=sym, timeframe=tf, strategy_mode="OU_ONLY",
                 macro_mode=macro, session_type=SESSION[sym], source="LOCAL_FROZEN")
    tr = r["trades_frame"].copy()
    tr["arm"] = arm_id(sym, macro)
    tr["cost_mult"] = mult
    path = ART / f"{arm_id(sym, macro)}_x{mult}_{'full' if full else 'trainval'}.csv"
    tr.to_csv(path, index=False)
    return dict(arm=arm_id(sym, macro), mult=mult, full=full, trades=len(tr), secs=round(time.time() - t0),
                config_hash=r["config_hash"], path=str(path))


def metrics(tr, tf, seed=SEED, boot=True):
    n = len(tr)
    out = dict(trades=n)
    if n == 0:
        return dict(out, net_pnl=0.0, profit_factor=0.0, max_drawdown_pct=0.0, expectancy_r=0.0)
    r = tr["net_r"].to_numpy(float)
    g = tr["gross_r"].to_numpy(float)
    wins, losses = r[r > 0], r[r <= 0]
    cum = np.cumsum(r)
    dd = float(np.max(np.maximum.accumulate(np.concatenate([[0], cum])) - np.concatenate([[0], cum])))
    gl = -losses.sum()
    out.update(expectancy_r=float(r.mean()), net_pnl=float(r.sum()), gross_r_sum=float(g.sum()),
               net_pnl_currency=float(tr["net_pnl"].sum()), profit_factor=float(wins.sum() / gl) if gl > 0 else float("inf"),
               win_rate=float((r > 0).mean()), avg_win_r=float(wins.mean()) if len(wins) else 0.0,
               avg_loss_r=float(losses.mean()) if len(losses) else 0.0, max_drawdown_r=dd, max_drawdown_pct=dd * 0.01)
    span_years = max((pd.to_datetime(tr["exit_time"]).max() - pd.to_datetime(tr["entry_time"]).min()).days / 365.25, 1e-9)
    sd = r.std(ddof=1) if n > 1 else 0.0
    out["sharpe_per_trade_annualised"] = float(r.mean() / sd * np.sqrt(n / span_years)) if sd > 0 else 0.0
    if boot and n > 1:
        rng = np.random.default_rng(seed)
        means = rng.choice(r, size=(10000, n), replace=True).mean(axis=1)
        out["ci95_expectancy"] = [float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))]
        out["p_one_sided_expectancy_gt0"] = float((np.sum(means <= 0) + 1) / (10000 + 1))
    return out


def split(tr, d, a, b):
    ent = pd.to_datetime(tr["entry_time"], utc=True)
    ta, tb = d.index[a], d.index[b]
    return tr[ent < ta], tr[(ent >= ta) & (ent < tb)], tr[ent >= tb]


def screen():
    from stigma.walk_forward import select_walk_forward_candidate
    jobs = [(s, m, 1.0, False) for s, m in ARMS]
    with ProcessPoolExecutor(6) as ex:
        res = list(ex.map(run_job, jobs))
    locked, rows = [], []
    for s, m in ARMS:
        d, a, b, tf = load(s)
        tr = pd.read_csv(ART / f"{arm_id(s, m)}_x1.0_trainval.csv")
        t, v, _ = split(tr, d, a, b)
        assert len(_) == 0
        mt, mv = metrics(t, tf), metrics(v, tf)
        verdict = select_walk_forward_candidate(train_metrics=mt, val_metrics=mv, timeframe=tf)
        rows.append(dict(arm=arm_id(s, m), train=mt, val=mv, verdict=verdict.to_dict()))
        if verdict.selection_status == "FORWARD_CANDIDATE":
            locked.append(arm_id(s, m))
    out = dict(run_info=res, arms=rows, locked=locked)
    (ROOT / "reports" / "phase2_screening_results.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    (ROOT / "reports" / "phase2_locked_candidates.json").write_text(json.dumps({"locked": locked}, indent=2), encoding="utf-8")
    for r_ in rows:
        v = r_["verdict"]
        print(r_["arm"], v["selection_status"], "train", v["train_trades"], round(v["train_net_pnl"], 2), round(v["train_pf"], 3),
              "val", v["val_trades"], round(v["val_net_pnl"], 2), round(v["val_pf"], 3), v["reasons"])
    print("LOCKED", locked)


def oos():
    locked = json.loads((ROOT / "reports" / "phase2_locked_candidates.json").read_text())["locked"]
    jobs = [(s, m, x, True) for s, m in ARMS if arm_id(s, m) in locked for x in (1.0, 1.5, 2.0)]
    if not jobs:
        print("NO LOCKED ARMS; OOS never evaluated")
        return
    with ProcessPoolExecutor(min(12, len(jobs))) as ex:
        list(ex.map(run_job, jobs))
    results = {}
    for s, m in ARMS:
        aid = arm_id(s, m)
        if aid not in locked:
            continue
        d, a, b, tf = load(s)
        results[aid] = {}
        for x in (1.0, 1.5, 2.0):
            tr = pd.read_csv(ART / f"{aid}_x{x}_full.csv")
            _, _, o = split(tr, d, a, b)
            res = metrics(o, tf)
            ent = pd.to_datetime(o["entry_time"], utc=True)
            res["by_year"] = {str(y): metrics(g, tf, boot=False) for y, g in o.groupby(ent.dt.year)}
            if len(o) >= 3:
                vol = (o["initial_risk"] / o["entry"]).to_numpy()
                q = np.quantile(vol, [1 / 3, 2 / 3])
                lab = np.where(vol <= q[0], "low_vol", np.where(vol <= q[1], "mid_vol", "high_vol"))
                res["by_vol_regime"] = {k: metrics(o[lab == k], tf, boot=False) for k in ("low_vol", "mid_vol", "high_vol")}
            results[aid][str(x)] = res
    (ROOT / "reports" / "phase2_oos_results.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: {x: (v["trades"], round(v["expectancy_r"], 4), v.get("ci95_expectancy")) for x, v in r.items()} for k, r in results.items()}, indent=1))


if __name__ == "__main__":
    {"screen": screen, "oos": oos}[sys.argv[1]]()
