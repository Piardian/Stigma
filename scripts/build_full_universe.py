"""Migrate/build separated Phase 1 Strategy Registry (`reports/whitelist.json`) without fabricating approval.

Resolves Phase 1 Defect E in scripts:
- Preserves historical `REJECTED` and `INCONCLUSIVE` outcomes from `walk_forward_matrix.json`.
- Classifies unvalidated universe specs as `DISCOVERY_CANDIDATE` (NEVER `WHITELISTED`!).
- Reclassifies historical Phase 5 OOS-selected entries honestly as `HISTORICAL_WHITELIST_LEAKED_OOS`
  (NEVER `CONFIRMED_POSITIVE_EDGE`), while explicitly highlighting the Phase 2 research priority scope:
    * Priority 1 OU: `NAS100 M15 OU_ONLY`, `USDJPY H1 OU_ONLY`
    * Priority 2 OU: `BTCUSDT H1 OU_ONLY`
    * Separate Momentum Research: `USDJPY M15 MOM_ONLY`
- Separates legacy `"Begonya_Macro"` entries that actually ran `EMA200_Direction` in historical
  walk-forward runs vs true `External_Begonya_Macro` causal discovery candidates.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from stigma.config import load_research_config
from stigma.strategy_identity import build_strategy_identity

COSTS = {
    "EURUSD": {"spread": 0.00010, "commission": 0.00004, "slippage": 0.00002},
    "GBPUSD": {"spread": 0.00014, "commission": 0.00004, "slippage": 0.00003},
    "USDJPY": {"spread": 0.012, "commission": 0.005, "slippage": 0.003},
    "USDCHF": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
    "USDCAD": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
    "AUDUSD": {"spread": 0.00012, "commission": 0.00004, "slippage": 0.00003},
    "NZDUSD": {"spread": 0.00015, "commission": 0.00004, "slippage": 0.00003},
    "CADCHF": {"spread": 0.00018, "commission": 0.00004, "slippage": 0.00003},
    "EURGBP": {"spread": 0.00014, "commission": 0.00004, "slippage": 0.00003},
    "EURJPY": {"spread": 0.015, "commission": 0.005, "slippage": 0.003},
    "GBPJPY": {"spread": 0.025, "commission": 0.005, "slippage": 0.005},
    "AUDJPY": {"spread": 0.015, "commission": 0.005, "slippage": 0.004},
    "EURAUD": {"spread": 0.00018, "commission": 0.00004, "slippage": 0.00004},
    "EURCAD": {"spread": 0.00015, "commission": 0.00004, "slippage": 0.00004},
    "GBPCHF": {"spread": 0.00020, "commission": 0.00004, "slippage": 0.00004},
    "XAUUSD": {"spread": 0.35, "commission": 0.15, "slippage": 0.10},
    "XAGUSD": {"spread": 0.040, "commission": 0.015, "slippage": 0.010},
    "XPTUSD": {"spread": 4.50, "commission": 1.50, "slippage": 1.00},
    "NAS100": {"spread": 2.0, "commission": 1.0, "slippage": 1.0},
    "SP500":  {"spread": 0.80, "commission": 0.30, "slippage": 0.30},
    "US30":   {"spread": 3.50, "commission": 1.50, "slippage": 1.50},
    "DAX40":  {"spread": 1.50, "commission": 0.80, "slippage": 0.80},
    "UK100":  {"spread": 1.50, "commission": 0.80, "slippage": 0.80},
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

UNIVERSE_DISCOVERY_SPECS = [
    {"symbol": "EURUSD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPUSD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "USDCHF", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "USDCHF", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "USDCAD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "USDCAD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "AUDUSD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "AUDUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "NZDUSD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "NZDUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "CADCHF", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "CADCHF", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURGBP", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURGBP", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "AUDJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "AUDJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURAUD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURAUD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURCAD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURCAD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPCHF", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPCHF", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "XAUUSD", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "XAUUSD", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "XAGUSD", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "XAGUSD", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "XPTUSD", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "XPTUSD", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "NAS100", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "SP500", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "SP500", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "US30", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "US30", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "DAX40", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "DAX40", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "UK100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "UK100", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5"},
    {"symbol": "BTCUSDT", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "ETHUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "ETHUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "SOLUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "SOLUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "BNBUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "BNBUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "XRPUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "XRPUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "DOGEUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "DOGEUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "ADAUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "ADAUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "AVAXUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "AVAXUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "LINKUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "LINKUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "SUIUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "SUIUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "BINANCE"},
]


def build_separated_registry(
    reports_dir: Path | str | None = None,
) -> dict:
    rdir = Path(reports_dir) if reports_dir is not None else ROOT / "reports"
    matrix_path = rdir / "walk_forward_matrix.json"
    whitelist_path = rdir / "whitelist.json"

    cfg_loaded = load_research_config()
    cfg_hash = cfg_loaded.config_hash
    model_ver = str(cfg_loaded.data.get("model_version", "stigma-phase1-v1"))

    hist_matrix = json.loads(matrix_path.read_text(encoding="utf-8")) if matrix_path.exists() else {}

    forward_candidates = []
    historical_whitelisted = []
    historical_rejected = []
    historical_inconclusive = []
    discovery_candidates = []
    seen_ids: set[str] = set()

    # Phase 2 Research Scope Forward Candidates (explicitly isolated & labeled, NOT confirmed positive edge!)
    research_scope_specs = [
        # Priority 1 OU
        {"symbol": "NAS100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5", "research_priority": "PRIORITY_1_OU"},
        {"symbol": "NAS100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "EMA200_Direction", "source": "MT5", "research_priority": "PRIORITY_1_OU"},
        {"symbol": "NAS100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "macro_mode": "External_Begonya_Macro", "source": "MT5", "research_priority": "PRIORITY_1_OU"},
        {"symbol": "USDJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "MT5", "research_priority": "PRIORITY_1_OU"},
        {"symbol": "USDJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "EMA200_Direction", "source": "MT5", "research_priority": "PRIORITY_1_OU"},
        {"symbol": "USDJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "External_Begonya_Macro", "source": "MT5", "research_priority": "PRIORITY_1_OU"},
        # Priority 2 OU
        {"symbol": "BTCUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "macro_mode": "Autonomous", "source": "BINANCE", "research_priority": "PRIORITY_2_OU"},
        # Separate Momentum Research
        {"symbol": "USDJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "macro_mode": "Autonomous", "source": "MT5", "research_priority": "SEPARATE_MOM_RESEARCH"},
    ]

    for spec in research_scope_specs:
        ident = build_strategy_identity(
            symbol=spec["symbol"],
            timeframe=spec["timeframe"],
            strategy_mode=spec["strategy_mode"],
            macro_mode=spec["macro_mode"],
            source=spec["source"],
            model_version=model_ver,
            config_hash=cfg_hash,
        )
        seen_ids.add(ident.strategy_id)
        is_mom_track = spec["research_priority"] == "SEPARATE_MOM_RESEARCH"
        spec_status = "HISTORICAL_WHITELIST_LEAKED_OOS" if is_mom_track else "FORWARD_CANDIDATE"
        forward_candidates.append({
            "strategy_id": ident.strategy_id,
            "identifier": f"{spec['symbol']}_{spec['timeframe']}_{spec['strategy_mode']}_{spec['macro_mode']}",
            "symbol": spec["symbol"],
            "timeframe": spec["timeframe"],
            "strategy_mode": spec["strategy_mode"],
            "macro_mode": spec["macro_mode"],
            "mode": spec["macro_mode"],
            "source": spec["source"],
            "model_version": model_ver,
            "config_hash": cfg_hash,
            "cost_parameters": COSTS[spec["symbol"]],
            "lifecycle_status": spec_status,
            "status": spec_status,
            "confirmed_positive_edge": False,
            "research_priority": spec["research_priority"],
            "audit_notes": (
                f"Phase 1 isolated {spec_status} ({spec['research_priority']}). "
                "Requires clean leak-free walk-forward & forward paper observation; NOT confirmed positive edge."
            ),
        })

    # Preserve ALL 56 historical matrix records honestly (REJECTED, INCONCLUSIVE, and HISTORICAL_WHITELIST_LEAKED_OOS)
    for m_key, m_val in hist_matrix.items():
        if not isinstance(m_val, dict):
            continue
        sym = m_val.get("symbol")
        tf = m_val.get("timeframe")
        s_mode = m_val.get("strategy_mode")
        raw_mode = m_val.get("mode", "Autonomous")
        src = m_val.get("source", "MT5")
        if not (sym and tf and s_mode):
            continue
        # Note: in historical Phase 5 matrix, `"Begonya_Macro"` actually executed `macro_bias="dynamic"` (EMA200)!
        true_hist_macro = "EMA200_Direction" if raw_mode == "Begonya_Macro" else "Autonomous"
        ident = build_strategy_identity(
            symbol=sym,
            timeframe=tf,
            strategy_mode=s_mode,
            macro_mode=true_hist_macro,
            source=src,
            model_version=model_ver,
            config_hash=cfg_hash,
        )
        hist_status = str(m_val.get("status", "")).upper()
        wf = m_val.get("walk_forward", {})
        rec_base = {
            "strategy_id": ident.strategy_id,
            "historical_identifier": m_key,
            "symbol": sym,
            "timeframe": tf,
            "strategy_mode": s_mode,
            "macro_mode": true_hist_macro,
            "historical_mode_label": raw_mode,
            "source": src,
            "model_version": model_ver,
            "config_hash": cfg_hash,
            "cost_parameters": m_val.get("cost_parameters", COSTS.get(sym, {})),
            "confirmed_positive_edge": False,
            "historical_metrics_contaminated_warning": (
                "Historical Phase 5 matrix used OOS & Full PnL in selection, silently used H1 dynamic_time_stop "
                "default on M15, and labeled internal EMA200 direction as Begonya_Macro."
            ),
            "historical_oos_metrics": wf.get("oos", {}),
            "historical_train_metrics": wf.get("train", {}),
            "historical_val_metrics": wf.get("val", {}),
        }

        if hist_status == "WHITELISTED":
            rec_base["lifecycle_status"] = "HISTORICAL_WHITELIST_LEAKED_OOS"
            rec_base["status"] = "HISTORICAL_WHITELIST_LEAKED_OOS"
            historical_whitelisted.append(rec_base)
        elif hist_status == "REJECTED":
            rec_base["lifecycle_status"] = "HISTORICAL_REJECTED"
            rec_base["status"] = "HISTORICAL_REJECTED"
            historical_rejected.append(rec_base)
        else:
            rec_base["lifecycle_status"] = "HISTORICAL_INCONCLUSIVE"
            rec_base["status"] = "HISTORICAL_INCONCLUSIVE"
            historical_inconclusive.append(rec_base)
        seen_ids.add(ident.strategy_id)

    # Remaining universe specs -> DISCOVERY_CANDIDATE (blocked from scanner by default!)
    for spec in UNIVERSE_DISCOVERY_SPECS:
        ident = build_strategy_identity(
            symbol=spec["symbol"],
            timeframe=spec["timeframe"],
            strategy_mode=spec["strategy_mode"],
            macro_mode=spec["macro_mode"],
            source=spec["source"],
            model_version=model_ver,
            config_hash=cfg_hash,
        )
        if ident.strategy_id in seen_ids:
            continue
        seen_ids.add(ident.strategy_id)
        discovery_candidates.append({
            "strategy_id": ident.strategy_id,
            "identifier": f"{spec['symbol']}_{spec['timeframe']}_{spec['strategy_mode']}_{spec['macro_mode']}",
            "symbol": spec["symbol"],
            "timeframe": spec["timeframe"],
            "strategy_mode": spec["strategy_mode"],
            "macro_mode": spec["macro_mode"],
            "mode": spec["macro_mode"],
            "source": spec["source"],
            "model_version": model_ver,
            "config_hash": cfg_hash,
            "cost_parameters": COSTS[spec["symbol"]],
            "lifecycle_status": "DISCOVERY_CANDIDATE",
            "status": "DISCOVERY_CANDIDATE",
            "confirmed_positive_edge": False,
            "audit_notes": "Unvalidated universe discovery specification. Blocked from default live/paper whitelist scanner.",
        })

    registry = {
        "version": "7.0.0-phase1-isolated",
        "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "config_hash": cfg_hash,
        "model_version": model_ver,
        "confirmed_positive_edge": "NONE",
        "forward_candidates": forward_candidates,
        "historical_whitelisted_strategies": historical_whitelisted,
        "discovery_candidates": discovery_candidates,
        "historical_rejected_strategies": historical_rejected,
        "historical_inconclusive_strategies": historical_inconclusive,
        "summary": {
            "confirmed_positive_edge_count": 0,
            "forward_candidates_count": len(forward_candidates),
            "historical_whitelisted_leaked_oos_count": len(historical_whitelisted),
            "discovery_candidates_count": len(discovery_candidates),
            "historical_rejected_count": len(historical_rejected),
            "historical_inconclusive_count": len(historical_inconclusive),
            "status": "PHASE1_SEPARATED_REGISTRY_NO_CONFIRMED_POSITIVE_EDGE",
        },
    }

    whitelist_path.parent.mkdir(parents=True, exist_ok=True)
    whitelist_path.write_text(json.dumps(registry, indent=2), encoding="utf-8")
    return registry


if __name__ == "__main__":
    reg = build_separated_registry()
    print(json.dumps(reg["summary"], indent=2))
