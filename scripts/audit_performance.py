"""Audit historical and schema-v3 paper simulation performance without conflating legacy vs isolated trades."""
from __future__ import annotations

import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
PERF_PATH = ROOT / "reports" / "performance_tracker.json"


def run_audit(perf_path: Path = PERF_PATH) -> dict:
    data = json.loads(perf_path.read_text(encoding="utf-8"))
    history = data.get("history", [])
    if not history:
        print("No closed simulation trades recorded.")
        return {"total_trades": 0}

    df = pd.DataFrame(history)
    print("=== STIGMA PAPER SIMULATION AUDIT (NOT BROKER FILLS) ===")
    print("Total Simulated Trades:", len(df))
    print("Total Simulated Net PnL ($):", round(float(df["net_pnl"].sum()), 2))
    print("Total Simulated Net R:", round(float(df["net_r"].sum()), 4))
    print("Total Simulated Gross R:", round(float(df["gross_r"].sum()), 4))

    has_sid = df["strategy_id"].notna() if "strategy_id" in df.columns else pd.Series([False] * len(df))
    print(f"Schema v3 Fully Attributed Trades (with unique strategy_id): {int(has_sid.sum())}")
    print(f"Legacy Pre-Phase-1 Incomplete Attribution Trades: {int((~has_sid).sum())}")
    return {
        "total_trades": len(df),
        "fully_attributed": int(has_sid.sum()),
        "legacy_incomplete": int((~has_sid).sum()),
    }


if __name__ == "__main__":
    run_audit()
