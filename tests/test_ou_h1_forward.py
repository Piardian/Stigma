import json
from pathlib import Path
import pandas as pd
import numpy as np

import run_ou_h1_forward as runner


def test_constants_and_isolation():
    assert runner.LIVE_ORDERS_ENABLED is False
    assert runner.RISK_USD == 10.0
    assert len(runner.SYMBOLS_24) == 24
    assert runner.OUT_DIR.name == "STIGMA_OU_H1_FORWARD_TEST"


def test_hashes_deterministic():
    c1, cfg1 = runner.compute_code_config_hashes()
    c2, cfg2 = runner.compute_code_config_hashes()
    assert c1 == c2 and len(c1) == 16
    assert cfg1 == cfg2 and len(cfg1) == 16


def test_run_cycle_isolated(tmp_path, monkeypatch):
    idx = pd.date_range("2026-12-01", periods=200, freq="1h", tz="UTC")
    df = pd.DataFrame({
        "open": np.linspace(100, 101, 200),
        "high": np.linspace(100.5, 101.5, 200),
        "low": np.linspace(99.5, 100.5, 200),
        "close": np.linspace(100.1, 101.1, 200),
        "volume": np.ones(200) * 100.0,
    }, index=idx)

    monkeypatch.setattr(runner, "fetch_binance", lambda sym, tf, bars, pause=0.02: df)
    monkeypatch.setattr(runner, "fetch_mt5", lambda sym, tf, bars: df)

    logger = runner.setup_logger(tmp_path / "watcher.log")
    health = runner.run_cycle(tmp_path, logger, {}, "code123", "cfg123")
    assert health["bars_evaluated"] == 24
    assert health["live_orders_enabled"] is False
    assert (tmp_path / "cursors.json").exists()
    assert (tmp_path / "operational_health.json").exists()
    assert (tmp_path / "test_state.json").exists()
    assert (tmp_path / "OU_H1_TRADE_LEDGER.csv").exists()
