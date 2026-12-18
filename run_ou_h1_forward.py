"""Isolated Prospective Shadow Runner for HYP-STIGMA-OU-H1-001.

Strictly isolated from reports/ and PID 18708: all logs, cursors, positions,
and trade ledgers are stored under STIGMA_OU_H1_FORWARD_TEST/.
Shadow-only: live broker order execution is disabled.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import msvcrt
import os
import time
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from stigma.data.binance_data import fetch_binance
from stigma.data.mt5_data import fetch_mt5
from stigma.decision import WINDOW_BARS, evaluate_closed_bar
from stigma.position_engine import advance_position, fill_next_open

ROOT_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT_DIR / "STIGMA_OU_H1_FORWARD_TEST"
SPEC_DIR = ROOT_DIR / "STIGMA_OU_H1_FINAL_TEST_SPEC"

HYPOTHESIS_ID = "HYP-STIGMA-OU-H1-001"
TIMEFRAME = "H1"
STRATEGY_MODE = "OU_ONLY"
MACRO_MODE = "Autonomous"
MACRO_BIAS = 0
RISK_USD = 10.0
LIVE_ORDERS_ENABLED = False
LOCK_PATH = OUT_DIR / "runner.lock"

SYMBOLS_24 = [
    ("BTCUSDT", "BINANCE"), ("EURUSD", "MT5"), ("GBPUSD", "MT5"), ("USDCHF", "MT5"),
    ("USDCAD", "MT5"), ("AUDUSD", "MT5"), ("NZDUSD", "MT5"), ("CADCHF", "MT5"),
    ("EURGBP", "MT5"), ("EURJPY", "MT5"), ("GBPJPY", "MT5"), ("AUDJPY", "MT5"),
    ("EURAUD", "MT5"), ("EURCAD", "MT5"), ("GBPCHF", "MT5"), ("ETHUSDT", "BINANCE"),
    ("SOLUSDT", "BINANCE"), ("BNBUSDT", "BINANCE"), ("XRPUSDT", "BINANCE"), ("DOGEUSDT", "BINANCE"),
    ("ADAUSDT", "BINANCE"), ("AVAXUSDT", "BINANCE"), ("LINKUSDT", "BINANCE"), ("SUIUSDT", "BINANCE"),
]

LEDGER_FIELDS = [
    "trade_id", "hypothesis_id", "symbol", "timeframe", "strategy_mode", "macro_mode",
    "direction", "entry_timestamp", "exit_timestamp", "entry_price", "exit_price",
    "initial_risk_usd", "gross_pnl", "net_pnl", "gross_r", "net_r", "cost",
    "exit_reason", "schema_version", "code_hash", "config_hash",
]


def setup_logger(log_path: Path) -> logging.Logger:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("stigma_ou_h1_forward")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        fh = RotatingFileHandler(log_path, maxBytes=10 * 1024 * 1024, backupCount=3, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logger.addHandler(fh)
    return logger


def load_json(path: Path, default: Any) -> Any:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return default


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def load_cost_map() -> dict[str, dict[str, float]]:
    wl = load_json(ROOT_DIR / "reports" / "whitelist.json", {})
    costs: dict[str, dict[str, float]] = {}
    for s in wl.get("whitelisted_strategies", []):
        if s.get("timeframe") == TIMEFRAME and s.get("strategy_mode") == STRATEGY_MODE and s.get("mode") == MACRO_MODE:
            costs[s["symbol"]] = s.get("cost_parameters", {"spread": 0.0, "commission": 0.0, "slippage": 0.0})
    return costs


def compute_code_config_hashes() -> tuple[str, str]:
    h_code = hashlib.sha256()
    for rel in ("stigma/quant_engine.py", "stigma/decision.py", "stigma/position_engine.py", "run_ou_h1_forward.py"):
        p = ROOT_DIR / rel
        if p.exists():
            h_code.update(p.read_bytes())
    h_cfg = hashlib.sha256()
    for p in (SPEC_DIR / "PARAMETER_LOCK.json", SPEC_DIR / "STATISTICAL_TEST_SPEC.md"):
        if p.exists():
            h_cfg.update(p.read_bytes())
    return h_code.hexdigest()[:16], h_cfg.hexdigest()[:16]


def run_cycle(out_dir: Path, logger: logging.Logger, cost_map: dict[str, dict[str, float]], code_hash: str, config_hash: str) -> dict[str, Any]:
    if LIVE_ORDERS_ENABLED:
        raise RuntimeError("Live orders are strictly disabled in Shadow Mode.")

    cursors_path = out_dir / "cursors.json"
    pos_path = out_dir / "live_positions.json"
    tracker_path = out_dir / "performance_tracker.json"
    ledger_path = out_dir / "OU_H1_TRADE_LEDGER.csv"
    evaluation_path = out_dir / "OU_H1_EVALUATION_LEDGER.jsonl"
    if not hasattr(run_cycle, "_evaluation_ids"):
        loaded_eval_ids = set()
        if evaluation_path.exists():
            with evaluation_path.open("r", encoding="utf-8") as ef:
                for line in ef:
                    try:
                        loaded_eval_ids.add(json.loads(line)["event_id"])
                    except Exception:
                        continue
        run_cycle._evaluation_ids = loaded_eval_ids
    health_path = out_dir / "operational_health.json"
    state_path = out_dir / "test_state.json"

    cursors: dict[str, str] = load_json(cursors_path, {})
    positions: dict[str, dict[str, Any]] = load_json(pos_path, {})
    tracker: dict[str, Any] = load_json(tracker_path, {"total_trades": 0, "net_r": 0.0, "gross_r": 0.0, "net_pnl": 0.0, "seen_keys": []})
    seen_keys = set(tracker.get("seen_keys", []))

    if not ledger_path.exists():
        with ledger_path.open("w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=LEDGER_FIELDS).writeheader()

    bars_evaluated = 0
    trades_closed = 0
    errors = 0

    for sym, src in SYMBOLS_24:
        try:
            df = fetch_binance(sym, TIMEFRAME, WINDOW_BARS, pause=0.02) if src == "BINANCE" else fetch_mt5(sym, TIMEFRAME, WINDOW_BARS)
            if df is None or len(df) < 150:
                continue
            last_ts = str(df.index[-1])
            costs = cost_map.get(sym, {"spread": 0.0, "commission": 0.0, "slippage": 0.0})
            total_cost = float(costs.get("spread", 0.0) + costs.get("commission", 0.0) + costs.get("slippage", 0.0))
            if cursors.get(sym) == last_ts:
                # A prior run may have advanced the cursor before the decision
                # ledger was introduced. Persist the missing decision once,
                # without changing positions, cursors, strategy or parameters.
                evaluation_id = f"{sym}|{TIMEFRAME}|{last_ts}|{HYPOTHESIS_ID}"
                existing_eval_ids = getattr(run_cycle, "_evaluation_ids", set())
                if evaluation_id not in existing_eval_ids:
                    dec = evaluate_closed_bar(
                        df, cost_price=total_cost, strategy_mode=STRATEGY_MODE,
                        macro_bias=MACRO_BIAS, session_type="binance" if src == "BINANCE" else "mt5",
                        timeframe_minutes=60,
                    )
                    with evaluation_path.open("a", encoding="utf-8") as ef:
                        ef.write(json.dumps({
                            "event_id": evaluation_id,
                            "input_timestamp": last_ts,
                            "evaluation_timestamp": datetime.now(timezone.utc).isoformat(),
                            "symbol": sym,
                            "timeframe": TIMEFRAME,
                            "provider": "BINANCE_FUTURES" if src == "BINANCE" else "MT5_METAQUOTES_DEMO",
                            "decision": "SIGNAL" if dec.get("signal") else "NO_SIGNAL",
                            "signal": dec.get("signal"),
                            "order_routing": False,
                            "code_hash": code_hash,
                            "config_hash": config_hash,
                            "backfill_reason": "cursor_already_advanced_without_decision_record",
                        }, ensure_ascii=False, separators=(",", ":")) + "\n")
                    existing_eval_ids.add(evaluation_id)
                    run_cycle._evaluation_ids = existing_eval_ids
                continue

            # Advance open position if any
            if sym in positions:
                pos = positions[sym]
                candle = df.iloc[-1].to_dict()
                candle["time"] = last_ts
                closed = advance_position(pos, candle)
                if closed is not None:
                    dedup_key = f"{sym}|{TIMEFRAME}|{pos.get('entry_time')}|{HYPOTHESIS_ID}"
                    if dedup_key not in seen_keys:
                        seen_keys.add(dedup_key)
                        trades_closed += 1
                        tid = f"OU_H1_{tracker['total_trades'] + 1:04d}"
                        tracker["total_trades"] += 1
                        tracker["gross_r"] = round(tracker["gross_r"] + float(closed.get("gross_r", 0.0)), 4)
                        tracker["net_r"] = round(tracker["net_r"] + float(closed.get("net_r", 0.0)), 4)
                        tracker["net_pnl"] = round(tracker["net_pnl"] + float(closed.get("net_pnl", 0.0)), 2)
                        with ledger_path.open("a", newline="", encoding="utf-8") as f:
                            csv.DictWriter(f, fieldnames=LEDGER_FIELDS).writerow({
                                "trade_id": tid, "hypothesis_id": HYPOTHESIS_ID, "symbol": sym,
                                "timeframe": TIMEFRAME, "strategy_mode": STRATEGY_MODE, "macro_mode": MACRO_MODE,
                                "direction": pos.get("side"), "entry_timestamp": pos.get("entry_time"),
                                "exit_timestamp": last_ts, "entry_price": pos.get("entry"),
                                "exit_price": closed.get("exit"), "initial_risk_usd": RISK_USD,
                                "gross_pnl": round(float(closed.get("gross_r", 0.0)) * RISK_USD, 2),
                                "net_pnl": closed.get("net_pnl"), "gross_r": closed.get("gross_r"),
                                "net_r": closed.get("net_r"), "cost": total_cost,
                                "exit_reason": closed.get("exit_reason"), "schema_version": 2,
                                "code_hash": code_hash, "config_hash": config_hash,
                            })
                    del positions[sym]

            # Evaluate closed bar for new entry
            if sym not in positions:
                evaluation_ts = datetime.now(timezone.utc).isoformat()
                dec = evaluate_closed_bar(
                    df, cost_price=total_cost, strategy_mode=STRATEGY_MODE,
                    macro_bias=MACRO_BIAS, session_type="binance" if src == "BINANCE" else "mt5",
                    timeframe_minutes=60,
                )
                evaluation_id = f"{sym}|{TIMEFRAME}|{last_ts}|{HYPOTHESIS_ID}"
                existing_eval_ids = getattr(run_cycle, "_evaluation_ids", set())
                if evaluation_id not in existing_eval_ids:
                    with evaluation_path.open("a", encoding="utf-8") as ef:
                        ef.write(json.dumps({
                            "event_id": evaluation_id,
                            "input_timestamp": last_ts,
                            "evaluation_timestamp": evaluation_ts,
                            "symbol": sym,
                            "timeframe": TIMEFRAME,
                            "provider": "BINANCE_FUTURES" if src == "BINANCE" else "MT5_METAQUOTES_DEMO",
                            "decision": "SIGNAL" if dec.get("signal") else "NO_SIGNAL",
                            "signal": dec.get("signal"),
                            "order_routing": False,
                            "code_hash": code_hash,
                            "config_hash": config_hash,
                        }, ensure_ascii=False, separators=(",", ":")) + "\n")
                    existing_eval_ids.add(evaluation_id)
                    run_cycle._evaluation_ids = existing_eval_ids
                if dec.get("signal"):
                    risk_dist = abs(float(dec["signal"]["entry"]) - float(dec["signal"]["stop_loss"]))
                    units = RISK_USD / risk_dist if risk_dist > 1e-12 else 1.0
                    entry_candle = df.iloc[-1].to_dict()
                    # The position engine requires the causal bar timestamp for
                    # entry accounting and duplicate/replay protection.
                    entry_candle["time"] = last_ts
                    pos = fill_next_open(dec["signal"], entry_candle, units=units, cost_price=total_cost)
                    pos["entry_time"] = last_ts
                    positions[sym] = pos

            cursors[sym] = last_ts
            bars_evaluated += 1
        except Exception as exc:
            errors += 1
            logger.error("Error processing %s: %s", sym, exc)

    tracker["seen_keys"] = sorted(seen_keys)
    save_json(cursors_path, cursors)
    save_json(pos_path, positions)
    save_json(tracker_path, tracker)

    now_utc = datetime.now(timezone.utc).isoformat()
    health = {
        "pid": os.getpid(),
        "hypothesis_id": HYPOTHESIS_ID,
        "last_cycle_utc": now_utc,
        "bars_evaluated": bars_evaluated,
        "trades_closed_this_cycle": trades_closed,
        "errors": errors,
        "live_orders_enabled": LIVE_ORDERS_ENABLED,
        "status": "EVALUATOR_ACTIVE",
    }
    save_json(health_path, health)
    save_json(state_path, {
        "hypothesis_id": HYPOTHESIS_ID,
        "status": "RUNNING",
        "last_update_utc": now_utc,
        "total_trades": tracker["total_trades"],
        "net_r": tracker["net_r"],
        "code_hash": code_hash,
        "config_hash": config_hash,
    })
    logger.info("Cycle complete: bars_evaluated=%d, trades_closed=%d, errors=%d", bars_evaluated, trades_closed, errors)
    return health


def main() -> None:
    p = argparse.ArgumentParser(description="Isolated OU H1 Forward Shadow Runner")
    p.add_argument("--watch", action="store_true", help="Run continuous polling loop")
    p.add_argument("--interval-sec", type=int, default=60, help="Polling interval in seconds")
    p.add_argument("--once", action="store_true", help="Run a single evaluator cycle and exit")
    args = p.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    lock_handle = LOCK_PATH.open("a+b")
    try:
        msvcrt.locking(lock_handle.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        lock_handle.close()
        return
    logger = setup_logger(OUT_DIR / "watcher.log")
    cost_map = load_cost_map()
    code_hash, config_hash = compute_code_config_hashes()
    logger.info("Starting isolated OU H1 runner (PID=%d, risk_usd=%.2f, code_hash=%s)", os.getpid(), RISK_USD, code_hash)

    try:
        if args.once or not args.watch:
            run_cycle(OUT_DIR, logger, cost_map, code_hash, config_hash)
            return

        while True:
            run_cycle(OUT_DIR, logger, cost_map, code_hash, config_hash)
            time.sleep(args.interval_sec)
    finally:
        try:
            lock_handle.seek(0)
            msvcrt.locking(lock_handle.fileno(), msvcrt.LK_UNLCK, 1)
        finally:
            lock_handle.close()


if __name__ == "__main__":
    main()
