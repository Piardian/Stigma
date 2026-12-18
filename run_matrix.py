"""Walk-forward test matrix runner for Stigma Quant Engine (Phase 1 Integrity Hardened).

Phase 1 Integrity Rules Enforced:
1. OOS Leakage Prevention (Defect D):
   - Candidate selection (`select_walk_forward_candidate`) depends EXCLUSIVELY on
     `train` (60%) and `val` (20%) metrics.
   - `oos` (20%) and `full` (100%, which contains OOS) are NEVER used in selection gates!
   - `oos` is evaluated strictly post-selection via `audit_locked_oos` with explicit
     multiple-testing (`num_hypotheses_tested`) and historical OOS reuse warnings.
   - No strategy is ever classified as `CONFIRMED_POSITIVE_EDGE` from historical matrix scans.
2. Macro Causality & Separation (Defect C):
   - Separates `Autonomous`, `EMA200_Direction` (internal price vs 200-EMA filter, never called
     Begonya Macro), and `External_Begonya_Macro` (true external `macro_gate_history.jsonl`
     evaluated under `macro_timestamp <= decision_timestamp`).
3. Timeframe Propagation & Config Hash (Defects B & F):
   - Explicit `timeframe` and `timeframe_minutes` passed to every split.
   - `config_hash` recorded on every experiment and output artifact.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path
import pandas as pd

from stigma.backtest_engine import backtest
from stigma.config import load_research_config
from stigma.data.binance_data import fetch_binance
from stigma.data.mt5_data import fetch_mt5
from stigma.macro_gate import CausalMacroTimeline
from stigma.strategy_identity import build_strategy_identity, normalize_timeframe, VALID_TIMEFRAMES
from stigma.walk_forward import audit_locked_oos, select_walk_forward_candidate

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("matrix_runner")

# Realistic broker transaction costs (in price units — proxy model, not live fills)
COST_SPEC = {
    # Forex Majors (MT5)
    "EURUSD": {"spread": 0.00010, "commission": 0.00004, "slippage": 0.00002},
    "GBPUSD": {"spread": 0.00014, "commission": 0.00004, "slippage": 0.00003},
    "USDJPY": {"spread": 0.012, "commission": 0.005, "slippage": 0.003},
    "USDCHF": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
    "USDCAD": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
    "AUDUSD": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
    "NZDUSD": {"spread": 0.00015, "commission": 0.00004, "slippage": 0.00003},

    # Forex Crosses (MT5)
    "CADCHF": {"spread": 0.00018, "commission": 0.00004, "slippage": 0.00003},
    "EURGBP": {"spread": 0.00014, "commission": 0.00004, "slippage": 0.00003},
    "EURJPY": {"spread": 0.015, "commission": 0.005, "slippage": 0.003},
    "GBPJPY": {"spread": 0.025, "commission": 0.005, "slippage": 0.005},
    "AUDJPY": {"spread": 0.015, "commission": 0.005, "slippage": 0.004},
    "EURAUD": {"spread": 0.00018, "commission": 0.00004, "slippage": 0.00004},
    "EURCAD": {"spread": 0.00015, "commission": 0.00004, "slippage": 0.00004},
    "GBPCHF": {"spread": 0.00020, "commission": 0.00004, "slippage": 0.00004},

    # Metals / Commodities (MT5)
    "XAUUSD": {"spread": 0.35, "commission": 0.15, "slippage": 0.10},
    "XAGUSD": {"spread": 0.040, "commission": 0.015, "slippage": 0.010},
    "XPTUSD": {"spread": 4.50, "commission": 1.50, "slippage": 1.00},

    # Indices (MT5)
    "NAS100": {"spread": 2.0, "commission": 1.0, "slippage": 1.0},
    "SP500":  {"spread": 0.80, "commission": 0.30, "slippage": 0.30},
    "US30":   {"spread": 3.50, "commission": 1.50, "slippage": 1.50},
    "DAX40":  {"spread": 1.50, "commission": 0.80, "slippage": 0.80},
    "UK100":  {"spread": 1.50, "commission": 0.80, "slippage": 0.80},

    # Crypto (Binance)
    "BTCUSDT":  {"spread": 2.0, "commission": 50.0, "slippage": 3.0},
    "ETHUSDT":  {"spread": 0.20, "commission": 3.0, "slippage": 0.30},
    "SOLUSDT":  {"spread": 0.04, "commission": 0.12, "slippage": 0.04},
    "BNBUSDT":  {"spread": 0.10, "commission": 0.50, "slippage": 0.10},
    "XRPUSDT":  {"spread": 0.0002, "commission": 0.0008, "slippage": 0.0002},
    "DOGEUSDT": {"spread": 0.00002, "commission": 0.00006, "slippage": 0.00002},
    "ADAUSDT":  {"spread": 0.00005, "commission": 0.00015, "slippage": 0.00005},
    "AVAXUSDT": {"spread": 0.002, "commission": 0.008, "slippage": 0.002},
    "LINKUSDT": {"spread": 0.002, "commission": 0.010, "slippage": 0.002},
    "SUIUSDT":  {"spread": 0.0002, "commission": 0.0008, "slippage": 0.0002},
}

DATA_TARGETS = {
    "MT5": {
        "symbols": [
            "EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD",
            "CADCHF", "EURGBP", "EURJPY", "GBPJPY", "AUDJPY", "EURAUD", "EURCAD", "GBPCHF",
            "XAUUSD", "XAGUSD", "XPTUSD",
            "NAS100", "SP500", "US30", "DAX40", "UK100",
        ],
        "bars": {"M15": 50000, "H1": 35000},
    },
    "BINANCE": {
        "symbols": [
            "BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT",
            "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "SUIUSDT",
        ],
        "bars": {"M15": 100000, "H1": 35000},
    },
}

TIMEFRAMES = ["M15", "H1"]
STRATEGY_MODES = ["OU_ONLY", "MOM_ONLY"]
# Explicitly separated macro modes (no longer mislabeling EMA200 as Begonya_Macro!)
MACRO_MODES = ["Autonomous", "EMA200_Direction", "External_Begonya_Macro"]


def evaluate_wf_split(
    df: pd.DataFrame,
    cost: dict,
    *,
    macro_mode: str = "Autonomous",
    macro_bias: int = 0,
    external_macro_timeline: CausalMacroTimeline | None = None,
    symbol: str = "SIMULATED",
    source: str = "LOCAL",
    timeframe: str | None = None,
    tf_min: int | None = None,
    session_type: str = "auto",
    strategy_mode: str = "BOTH",
    num_hypotheses_tested: int = 1,
    historical_oos_already_reused: bool = True,
) -> dict:
    """Split data chronologically into Train (60%), Val (20%), OOS (20%).

    Does NOT compute or expose a leaked `full` split for model selection!
    """
    cfg_loaded = load_research_config()
    cfg = cfg_loaded.data
    wf_cfg = cfg["walk_forward"]

    tf_norm = normalize_timeframe(timeframe=timeframe, timeframe_minutes=tf_min)
    eff_tf_min = VALID_TIMEFRAMES[tf_norm]

    n = len(df)
    i_train = int(n * float(wf_cfg["train_ratio"]))
    i_val = int(n * (float(wf_cfg["train_ratio"]) + float(wf_cfg["val_ratio"])))

    df_train = df.iloc[:i_train]
    df_val = df.iloc[i_train:i_val]
    df_oos = df.iloc[i_val:]

    common_kw = dict(
        spread=cost["spread"],
        commission=cost["commission"],
        slippage=cost["slippage"],
        macro_bias=macro_bias,
        macro_mode=macro_mode,
        external_macro_timeline=external_macro_timeline,
        symbol=symbol,
        source=source,
        timeframe=tf_norm,
        timeframe_minutes=eff_tf_min,
        session_type=session_type,
        strategy_mode=strategy_mode,
        config=cfg,
    )

    res_train = backtest(df_train, **common_kw)
    res_val = backtest(df_val, **common_kw)
    res_oos = backtest(df_oos, **common_kw)

    t_train = res_train.pop("trades_frame")
    t_val = res_val.pop("trades_frame")
    t_oos = res_oos.pop("trades_frame")

    selection = select_walk_forward_candidate(
        train_metrics=res_train,
        val_metrics=res_val,
        timeframe=tf_norm,
        config=cfg,
    )
    oos_audit = audit_locked_oos(
        selection_verdict=selection,
        oos_metrics=res_oos,
        timeframe=tf_norm,
        num_hypotheses_tested=num_hypotheses_tested,
        historical_oos_already_reused=historical_oos_already_reused,
        config=cfg,
    )

    return {
        "config_hash": cfg_loaded.config_hash,
        "timeframe": tf_norm,
        "macro_mode": macro_mode,
        "train": res_train,
        "val": res_val,
        "oos": res_oos,
        "selection_verdict": selection.to_dict(),
        "oos_audit": oos_audit,
        "bars_total": n,
        "bars_train": len(df_train),
        "bars_val": len(df_val),
        "bars_oos": len(df_oos),
        "trades_train_count": len(t_train),
        "trades_val_count": len(t_val),
        "trades_oos_count": len(t_oos),
        "funnel_counts_insample": {
            k: int(res_train.get("funnel_counts", {}).get(k, 0)) + int(res_val.get("funnel_counts", {}).get(k, 0))
            for k in res_train.get("funnel_counts", {})
        },
    }


def run_all_matrices(macro_history_path: str | Path = "benchmark/macro_gate_history.jsonl") -> dict:
    cfg_loaded = load_research_config()
    cfg_hash = cfg_loaded.config_hash
    model_ver = str(cfg_loaded.data.get("model_version", "stigma-phase1-v1"))
    external_tl = CausalMacroTimeline.from_jsonl(macro_history_path)

    results = {}
    data_cache: dict[str, pd.DataFrame | None] = {}

    logger.info("=== STEP 1: Fetching MT5 Data (M15 & H1) ===")
    for sym in DATA_TARGETS["MT5"]["symbols"]:
        for tf in TIMEFRAMES:
            key = f"MT5_{sym}_{tf}"
            target_bars = DATA_TARGETS["MT5"]["bars"][tf]
            try:
                t0 = time.time()
                df = fetch_mt5(sym, timeframe=tf, bars=target_bars)
                data_cache[key] = df
                logger.info("Fetched %s: %d bars in %.2fs", key, len(df), time.time() - t0)
            except Exception as exc:
                logger.error("Failed fetching %s: %s", key, exc)
                data_cache[key] = None

    logger.info("=== STEP 2: Fetching Binance Data (M15 & H1) ===")
    for sym in DATA_TARGETS["BINANCE"]["symbols"]:
        for tf in TIMEFRAMES:
            key = f"BINANCE_{sym}_{tf}"
            target_bars = DATA_TARGETS["BINANCE"]["bars"][tf]
            try:
                t0 = time.time()
                df = fetch_binance(sym, timeframe=tf, bars=target_bars, pause=0.03)
                data_cache[key] = df
                logger.info("Fetched %s: %d bars in %.2fs", key, len(df), time.time() - t0)
            except Exception as exc:
                logger.error("Failed fetching %s: %s", key, exc)
                data_cache[key] = None

    all_symbols = (
        [("MT5", s) for s in DATA_TARGETS["MT5"]["symbols"]]
        + [("BINANCE", s) for s in DATA_TARGETS["BINANCE"]["symbols"]]
    )
    total_combos = len(all_symbols) * len(TIMEFRAMES) * len(STRATEGY_MODES) * len(MACRO_MODES)
    logger.info("=== STEP 3: Executing Leak-Free Walk-Forward Matrix (%d Combinations, config_hash=%s) ===", total_combos, cfg_hash[:12])
    combo_id = 0

    for source, sym in all_symbols:
        cost = COST_SPEC[sym]
        session_type = "binance" if source == "BINANCE" else "mt5"
        for tf in TIMEFRAMES:
            tf_min = VALID_TIMEFRAMES[tf]
            key = f"{source}_{sym}_{tf}"
            df = data_cache.get(key)

            for strat in STRATEGY_MODES:
                for macro_mode in MACRO_MODES:
                    combo_id += 1
                    ident = build_strategy_identity(
                        symbol=sym,
                        timeframe=tf,
                        strategy_mode=strat,
                        macro_mode=macro_mode,
                        source=source,
                        model_version=model_ver,
                        config_hash=cfg_hash,
                    )
                    combo_name = f"{sym}_{tf}_{strat}_{macro_mode}"
                    logger.info("[%d/%d] Running %s (%s)", combo_id, total_combos, ident.strategy_id, source)

                    if df is None or len(df) < 500:
                        results[combo_name] = {
                            "strategy_id": ident.strategy_id,
                            "config_hash": cfg_hash,
                            "lifecycle_status": "BLOCKED",
                            "status": "BLOCKED",
                            "reason": f"Data unavailable or insufficient for {key}",
                            "symbol": sym,
                            "timeframe": tf,
                            "strategy_mode": strat,
                            "macro_mode": macro_mode,
                            "source": source,
                        }
                        continue

                    t_start = time.time()
                    wf_data = evaluate_wf_split(
                        df,
                        cost,
                        macro_mode=macro_mode,
                        external_macro_timeline=external_tl if macro_mode == "External_Begonya_Macro" else None,
                        symbol=sym,
                        source=source,
                        timeframe=tf,
                        tf_min=tf_min,
                        session_type=session_type,
                        strategy_mode=strat,
                        num_hypotheses_tested=total_combos,
                        historical_oos_already_reused=True,
                    )
                    elapsed = time.time() - t_start

                    # Selection decision comes STRICTLY from Train+Validation (`selection_verdict`)!
                    decision = wf_data["selection_verdict"]["selection_status"]

                    results[combo_name] = {
                        "strategy_id": ident.strategy_id,
                        "config_hash": cfg_hash,
                        "model_version": model_ver,
                        "lifecycle_status": decision,
                        "status": decision,
                        "confirmed_positive_edge": False,
                        "symbol": sym,
                        "timeframe": tf,
                        "strategy_mode": strat,
                        "macro_mode": macro_mode,
                        "source": source,
                        "execution_model": "OHLC_BAR_SIMULATION",
                        "execution_time_sec": round(elapsed, 2),
                        "cost_parameters": cost,
                        "walk_forward": wf_data,
                    }

    out_dir = Path("reports")
    out_dir.mkdir(parents=True, exist_ok=True)
    matrix_file = out_dir / "walk_forward_matrix.json"
    matrix_file.write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")

    # Separate registry sections cleanly (NEVER classify candidates as WHITELISTED or CONFIRMED_POSITIVE_EDGE!)
    forward_candidates = [r for r in results.values() if r.get("lifecycle_status") == "FORWARD_CANDIDATE"]
    rejected_list = [r for r in results.values() if r.get("lifecycle_status") == "REJECTED"]
    inconclusive_list = [r for r in results.values() if r.get("lifecycle_status") == "INCONCLUSIVE"]
    blocked_list = [r for r in results.values() if r.get("lifecycle_status") == "BLOCKED"]

    registry_data = {
        "version": "7.0.0-phase1-isolated",
        "config_hash": cfg_hash,
        "model_version": model_ver,
        "decision_timestamp_utc": pd.Timestamp.now(tz="UTC").isoformat(),
        "selection_protocol": {
            "selection_splits_used": ["train", "val"],
            "oos_used_in_selection": False,
            "full_used_in_selection": False,
            "num_hypotheses_tested": total_combos,
            "confirmed_positive_edge_count": 0,
        },
        "forward_candidates": forward_candidates,
        "historical_rejected_strategies": rejected_list,
        "historical_inconclusive_strategies": inconclusive_list,
        "summary": {
            "total_evaluated": len(results),
            "forward_candidates": len(forward_candidates),
            "rejected": len(rejected_list),
            "inconclusive": len(inconclusive_list),
            "blocked": len(blocked_list),
            "confirmed_positive_edge": 0,
        },
    }
    whitelist_file = out_dir / "whitelist.json"
    whitelist_file.write_text(json.dumps(registry_data, indent=2, default=str), encoding="utf-8")
    logger.info("Leak-free matrix complete. Saved to %s and %s", matrix_file, whitelist_file)
    return results


if __name__ == "__main__":
    run_all_matrices()
