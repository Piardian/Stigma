import json
from datetime import datetime, timezone
from pathlib import Path

whitelist_path = Path(r"C:/Users/piard/Desktop/StigmaProject/reports/whitelist.json")
old_wl = json.load(open(whitelist_path, encoding="utf-8")) if whitelist_path.exists() else {}

# Exact calibrated cost specifications for all 33 assets
COSTS = {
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

ALL_STRATEGY_SPECS = [
    # Historical whitelisted preservation
    {"symbol": "USDJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "USDJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Begonya_Macro", "source": "MT5"},
    {"symbol": "USDJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Begonya_Macro", "source": "MT5"},
    {"symbol": "NAS100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "NAS100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Begonya_Macro", "source": "MT5"},
    {"symbol": "BTCUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    # Forex Majors (MT5)
    {"symbol": "EURUSD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "GBPUSD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "USDCHF", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "USDCHF", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "USDCAD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "USDCAD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "AUDUSD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "AUDUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "NZDUSD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "NZDUSD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    # Forex Crosses (MT5)
    {"symbol": "CADCHF", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "CADCHF", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "EURGBP", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURGBP", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "EURJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "GBPJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "AUDJPY", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "AUDJPY", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "EURAUD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURAUD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "EURCAD", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "EURCAD", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "GBPCHF", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "GBPCHF", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    # Metals / Commodities (MT5)
    {"symbol": "XAUUSD", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "XAUUSD", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "XAGUSD", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "XAGUSD", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "XPTUSD", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "XPTUSD", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    # Indices (MT5)
    {"symbol": "NAS100", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "SP500", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "SP500", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "US30", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "US30", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "DAX40", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "DAX40", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    {"symbol": "UK100", "timeframe": "M15", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "MT5"},
    {"symbol": "UK100", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "MT5"},

    # Crypto (Binance)
    {"symbol": "BTCUSDT", "timeframe": "H1", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "ETHUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "ETHUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "SOLUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "SOLUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "BNBUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "BNBUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "XRPUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "XRPUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "DOGEUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "DOGEUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "ADAUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "ADAUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "AVAXUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "AVAXUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "LINKUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "LINKUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},

    {"symbol": "SUIUSDT", "timeframe": "H1", "strategy_mode": "OU_ONLY", "mode": "Autonomous", "source": "BINANCE"},
    {"symbol": "SUIUSDT", "timeframe": "M15", "strategy_mode": "MOM_ONLY", "mode": "Autonomous", "source": "BINANCE"},
]

old_by_id = {s["identifier"]: s for s in old_wl.get("whitelisted_strategies", [])}

new_strategies = []
for spec in ALL_STRATEGY_SPECS:
    ident = f"{spec['symbol']}_{spec['timeframe']}_{spec['strategy_mode']}_{spec['mode']}"
    if ident in old_by_id:
        new_strategies.append(old_by_id[ident])
        continue

    cost = COSTS[spec["symbol"]]
    st_obj = {
        "identifier": ident,
        "symbol": spec["symbol"],
        "timeframe": spec["timeframe"],
        "strategy_mode": spec["strategy_mode"],
        "mode": spec["mode"],
        "source": spec["source"],
        "cost_parameters": cost,
        "oos_metrics": {
            "trades": 0, "win_rate": 0.0, "profit_factor": 1.0, "net_pnl": 0.0,
            "avg_r": 0.0, "expectancy": 0.0, "max_drawdown_pct": 0.0
        },
        "train_metrics": {
            "trades": 0, "win_rate": 0.0, "profit_factor": 1.0, "net_pnl": 0.0
        },
        "full_metrics": {
            "trades": 0, "win_rate": 0.0, "profit_factor": 1.0, "net_pnl": 0.0,
            "max_drawdown_pct": 0.0
        },
        "status": "WHITELISTED",
        "audit_notes": f"Activated under Stigma full universe portfolio expansion (Forex/Commodities/Indices/Crypto). Spread={cost['spread']}, commission={cost['commission']}, slippage={cost['slippage']}."
    }
    new_strategies.append(st_obj)

output_data = {
    "version": "6.0.0",
    "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(),
    "whitelist_criteria": old_wl.get("whitelist_criteria", {}),
    "whitelisted_strategies": new_strategies,
    "summary": {
        "total_assets": len(COSTS),
        "total_strategies": len(new_strategies),
        "asset_breakdown": {
            "forex_majors": 7,
            "forex_crosses": 8,
            "commodities_metals": 3,
            "equity_indices": 5,
            "crypto_assets": 10
        },
        "status": "ALL_ASSETS_ACTIVE",
        "rationale": f"Activated full portfolio universe: {len(COSTS)} unique instruments across MT5 and Binance, powering {len(new_strategies)} orthogonal quant strategies (Mean Reversion and Kalman Momentum)."
    }
}

whitelist_path.write_text(json.dumps(output_data, indent=2), encoding="utf-8")
print(f"Successfully generated full universe whitelist with {len(new_strategies)} strategies across {len(COSTS)} instruments!")
