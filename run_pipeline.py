"""Run a local research backtest, walk-forward split, or paper strategy scanner & monitor.

Phase 1 Integrity & Isolation Upgrades:
  - Uses unique 6-part `StrategyIdentity` across cursors, position tracker, SL cooldowns,
    deduplicator, and benchmark recorder so strategies sharing `(symbol, strategy_mode)`
    across timeframes (`M15` vs `H1`) or macro modes never collide.
  - Propagates explicit `timeframe` and `timeframe_minutes` through every decision call.
  - Separates `Autonomous`, `EMA200_Direction` (internal trend filter), and
    `External_Begonya_Macro` (causal external macro snapshot timeline).
  - Enforces whitelist/discovery separation via `load_and_filter_strategy_registry`:
    `DISCOVERY_CANDIDATE`, `HISTORICAL_REJECTED`, and `HISTORICAL_INCONCLUSIVE` entries
    are blocked from running in the paper scanner by default.
  - Reports actual runnable strategy counts and lifecycle breakdowns instead of hardcoded "6".
"""
from __future__ import annotations

if __name__ == "__main__" and ("--watch" in __import__("sys").argv):
    import runpy as _singleton_runpy
    from pathlib import Path as _SingletonPath
    _singleton_guard = _singleton_runpy.run_path(str(_SingletonPath(__file__).with_name("deployment_singleton.py")))
    _singleton_guard["acquire"](__file__)

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path
import pandas as pd

from stigma.backtest_engine import backtest, check_session_rules
from stigma.config import load_research_config
from stigma.data.binance_data import fetch_binance
from stigma.data.mt5_data import fetch_mt5
from stigma.execution_bridge import build_order_intent
from stigma.execution_notifier import (
    SignalDeduplicator,
    LivePerformanceTracker,
    LivePositionTracker,
    send_telegram_alert,
    send_telegram_close_alert,
    send_telegram_message,
    discover_telegram_chat_id,
    load_env_file,
)
from stigma.macro_gate import CausalMacroTimeline, load_macro_bias
from stigma.strategy_identity import (
    build_strategy_identity,
    normalize_timeframe,
    strategy_identity_from_mapping,
    VALID_TIMEFRAMES,
)
from stigma.walk_forward import (
    DEFAULT_SCANNER_ALLOWED_STATUSES,
    audit_locked_oos,
    load_and_filter_strategy_registry,
    select_walk_forward_candidate,
)

logger = logging.getLogger(__name__)


def run_walk_forward(
    df: pd.DataFrame,
    *,
    spread: float = 0.0,
    commission: float = 0.0,
    slippage: float = 0.0,
    macro_bias: int | str = 0,
    macro_mode: str | None = None,
    external_macro_timeline: CausalMacroTimeline | None = None,
    symbol: str = "SIMULATED",
    source: str = "LOCAL",
    timeframe: str | None = None,
    timeframe_minutes: int | None = None,
    strategy_mode: str = "BOTH",
    train_ratio: float | None = None,
    val_ratio: float | None = None,
    historical_oos_already_reused: bool = False,
    num_hypotheses_tested: int = 1,
) -> dict:
    """Chronological 3-way split: Train (60%), Validation (20%), Out-of-Sample (20%).

    Selection verdict uses ONLY Train and Validation metrics (`oos_inspected_for_selection=False`).
    """
    cfg_loaded = load_research_config()
    cfg = cfg_loaded.data
    wf_cfg = cfg["walk_forward"]

    tf_norm = (
        normalize_timeframe(timeframe=timeframe, timeframe_minutes=timeframe_minutes)
        if (timeframe is not None or timeframe_minutes is not None)
        else "M15"
    )
    tf_min = VALID_TIMEFRAMES[tf_norm]

    eff_train_ratio = float(wf_cfg["train_ratio"]) if train_ratio is None else float(train_ratio)
    eff_val_ratio = float(wf_cfg["val_ratio"]) if val_ratio is None else float(val_ratio)

    n = len(df)
    train_end = int(n * eff_train_ratio)
    val_end = int(n * (eff_train_ratio + eff_val_ratio))

    df_train = df.iloc[:train_end]
    df_val = df.iloc[train_end:val_end]
    df_oos = df.iloc[val_end:]

    common_kw = dict(
        spread=spread,
        commission=commission,
        slippage=slippage,
        macro_bias=macro_bias,
        macro_mode=macro_mode,
        external_macro_timeline=external_macro_timeline,
        symbol=symbol,
        source=source,
        timeframe=tf_norm,
        timeframe_minutes=tf_min,
        strategy_mode=strategy_mode,
        config=cfg,
    )

    res_train = backtest(df_train, **common_kw)
    res_val = backtest(df_val, **common_kw)
    res_oos = backtest(df_oos, **common_kw)

    train_trades = res_train.pop("trades_frame")
    val_trades = res_val.pop("trades_frame")
    oos_trades = res_oos.pop("trades_frame")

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
        "train": res_train,
        "val": res_val,
        "oos": res_oos,
        "selection_verdict": selection.to_dict(),
        "oos_audit": oos_audit,
        "train_bars": len(df_train),
        "val_bars": len(df_val),
        "oos_bars": len(df_oos),
        "all_trades": pd.concat([train_trades, val_trades, oos_trades], ignore_index=True),
    }


def evaluate_live_entry(history, **kwargs):
    """Public closed-bar scanner entry path, also exercised by parity replay."""
    from stigma.decision import evaluate_closed_bar
    return evaluate_closed_bar(history, **kwargs)


def scan_whitelisted_strategies(
    whitelist_file="reports/whitelist.json",
    deduplicator=None,
    position_tracker=None,
    send_alerts=True,
    verbose=True,
    benchmark_recorder=None,
    allowed_statuses: set[str] | frozenset[str] | None = None,
    macro_history_path: str | Path | None = None,
    isolation_mode: str | None = None,
):
    """Closed-bar paper scanner with strict strategy isolation, causal macro, and status gating."""
    from stigma.decision import MIN_BARS, WINDOW_BARS
    from stigma.benchmark_recorder import BenchmarkRecorder

    path = Path(whitelist_file)
    if not path.exists():
        logger.error("Whitelist/registry file not found: %s", path)
        return [], {}

    strategies, reg_diag = load_and_filter_strategy_registry(
        path,
        allowed_statuses=allowed_statuses,
    )
    logger.info(
        "SCANNER_RUNNABLE count=%d strategy_ids=%s",
        len(strategies), [s.get("strategy_id") for s in strategies],
    )
    if verbose:
        logger.info(
            "Registry loaded from %s: total=%d, runnable=%d, blocked=%d, status_counts=%s",
            path,
            reg_diag["total_entries"],
            reg_diag["runnable_count"],
            reg_diag["blocked_from_scanner_count"],
            reg_diag["status_counts"],
        )

    strategies.sort(key=lambda s: 0 if str(s.get("timeframe", "")).upper() == "H1" else 1)
    cache = {}
    last_times = {}
    signals = []

    cfg_loaded = load_research_config()
    cfg = cfg_loaded.data
    cfg_hash = cfg_loaded.config_hash
    # isolation_mode: 'independent_research' disables the shared currency cap so variants don't censor
    # each other; 'portfolio' enforces it. Default comes from effective config.
    if isolation_mode is None:
        enforce_ccy = bool(cfg["risk"].get("enforce_currency_exposure_limit", True))
    else:
        if isolation_mode not in ("portfolio", "independent_research"):
            raise ValueError(f"Invalid isolation_mode {isolation_mode!r}")
        enforce_ccy = isolation_mode == "portfolio"

    if benchmark_recorder is None and "PYTEST_CURRENT_TEST" not in os.environ:
        benchmark_recorder = BenchmarkRecorder()

    # Snapshot latest external macro gate if recorder exists, then build causal timeline
    if benchmark_recorder is not None:
        try:
            benchmark_recorder.snapshot_macro_gate()
        except Exception:
            pass

    eff_macro_hist_path = (
        Path(macro_history_path)
        if macro_history_path is not None
        else (
            benchmark_recorder.macro_history_path
            if benchmark_recorder is not None
            else Path(__file__).resolve().parent / "benchmark" / "macro_gate_history.jsonl"
        )
    )
    needs_external_macro = any(str(s.get("macro_mode", "")).strip() == "External_Begonya_Macro" for s in strategies)
    external_macro_timeline = (
        CausalMacroTimeline.from_jsonl(eff_macro_hist_path)
        if needs_external_macro
        else CausalMacroTimeline([])
    )

    for st in strategies:
        src = str(st["source"]).upper()
        sym = str(st["symbol"]).upper()
        tf = normalize_timeframe(timeframe=str(st["timeframe"]))
        minutes = VALID_TIMEFRAMES[tf]
        mode = str(st["strategy_mode"]).upper()
        macro_mode = str(st["macro_mode"])

        ident = strategy_identity_from_mapping(
            st,
            default_source=src,
            model_version=str(cfg.get("model_version", "stigma-phase1-v1")),
            config_hash=cfg_hash,
        )
        strat_id = ident.strategy_id

        key = (src, sym, tf)
        if key not in cache:
            try:
                bars = (
                    fetch_binance(sym, tf, WINDOW_BARS, pause=0.02)
                    if src == "BINANCE"
                    else fetch_mt5(sym, tf, WINDOW_BARS)
                )
                cache[key] = bars if bars is not None and len(bars) >= MIN_BARS else None
            except Exception:
                logger.exception("Could not fetch %s", key)
                cache[key] = None
        df = cache[key]
        if df is None:
            continue

        last_times[strat_id] = str(df.index[-1])
        session = "binance" if src == "BINANCE" else "mt5"
        costs = st.get("cost_parameters", {})
        total_cost = sum(costs.get(k, 0.0) for k in ("spread", "commission", "slippage"))

        cursor = position_tracker.last_evaluated(ident) if position_tracker else None
        pos = position_tracker.get_position(ident) if position_tracker else None
        if cursor is None and pos:
            cursor = pos.get("last_processed_time", pos.get("signal_time", pos.get("entry_time")))
        cursor_time = pd.Timestamp(cursor) if cursor is not None else None
        if cursor_time is not None and cursor_time < df.index[0] - pd.Timedelta(minutes=minutes):
            logger.error("History gap for %s: refusing to skip position candles", strat_id)
            continue

        unseen = [
            j
            for j, t in enumerate(df.index)
            if (cursor_time is None and j == len(df) - 1)
            or (cursor_time is not None and t > cursor_time)
        ]
        if unseen and cursor is not None and unseen[0] < len(df) - 1:
            requested = WINDOW_BARS + len(unseen) - 1
            try:
                extended = (
                    fetch_binance(sym, tf, requested, pause=0.02)
                    if src == "BINANCE"
                    else fetch_mt5(sym, tf, requested)
                )
            except Exception:
                logger.exception("Could not retrieve catch-up history: %s", key)
                continue
            if extended is None or len(extended) < requested or extended.index[-1] != df.index[-1]:
                logger.error("Incomplete catch-up history: %s", key)
                continue
            df = extended
            unseen = [j for j, t in enumerate(df.index) if t > cursor_time]

        for j in unseen:
            t = df.index[j]
            candle = {k: float(df[k].iloc[j]) for k in ("open", "high", "low", "close")}
            candle["time"] = str(t)
            had_position = position_tracker is not None and position_tracker.has_position(ident)
            if had_position:
                pos = position_tracker.get_position(ident)
                level = atr = 0.0
                if mode == "MOM_ONLY" or (pos and pos.get("regime") == "KALMAN_MOMENTUM"):
                    if j < MIN_BARS:
                        logger.error("Insufficient prior history for causal trailing: %s", strat_id)
                        break
                    prior = evaluate_live_entry(
                        df.iloc[:j],
                        cost_price=total_cost,
                        strategy_mode=mode,
                        macro_mode=macro_mode,
                        external_macro_timeline=external_macro_timeline,
                        symbol=sym,
                        session_type=session,
                        timeframe=tf,
                        timeframe_minutes=minutes,
                        config=cfg,
                    )
                    level, atr = prior["kalman_level"], prior["atr"]
                _, weekend = check_session_rules(t, session)
                closed, stats = position_tracker.update_candle(
                    ident,
                    candle,
                    kalman_level=level,
                    atr=atr,
                    should_weekend_close=weekend,
                )
                if closed is not None and send_alerts:
                    send_telegram_close_alert(closed, stats)
            else:
                if j + 1 < MIN_BARS:
                    logger.error("Insufficient decision history during catch-up: %s", strat_id)
                    break
                d = evaluate_live_entry(
                    df.iloc[:j + 1],
                    cost_price=total_cost,
                    strategy_mode=mode,
                    macro_mode=macro_mode,
                    external_macro_timeline=external_macro_timeline,
                    symbol=sym,
                    session_type=session,
                    timeframe=tf,
                    timeframe_minutes=minutes,
                    config=cfg,
                )
                reason_str = d.get("reason", d.get("veto", "NO_SIGNAL" if d.get("signal") is None else "SIGNAL"))
                logger.info(
                    "ENTRY_DECISION strategy_id=%s symbol=%s tf=%s mode=%s macro=%s bar=%s signal=%s reason=%s",
                    strat_id, sym, tf, mode, macro_mode, t, d.get("signal") is not None, reason_str,
                )
                if benchmark_recorder is not None:
                    try:
                        benchmark_recorder.record_evaluation(
                            sym, tf, mode, macro_mode, t, d,
                            strategy_id=strat_id, config_hash=cfg_hash,
                        )
                    except Exception:
                        pass
                if d["signal"] is not None:
                    macro_res = d.get("macro_resolution") or {}
                    payload = {
                        **d["signal"],
                        "strategy_id": strat_id,
                        "config_hash": cfg_hash,
                        "model_version": ident.model_version,
                        "lifecycle_status": st.get("lifecycle_status"),
                        "execution_model": "OHLC_PAPER_SIMULATION",
                        "symbol": sym,
                        "timeframe": tf,
                        "source": src,
                        "strategy_mode": mode,
                        "macro_mode": macro_mode,
                        "macro_source_type": macro_res.get("macro_source_type"),
                        "macro_status": macro_res.get("status"),
                        "macro_timestamp": macro_res.get("macro_timestamp"),
                        "bar_time": str(t),
                        "signal_id": f"{strat_id}:{t.isoformat()}:{d['signal'].get('side', 'NA')}",
                        "z_score": d["z_score"],
                        "regime": d["regime"]["label"],
                    }
                    is_new = deduplicator is None or deduplicator.should_emit(ident, str(t))
                    if is_new:
                        if position_tracker:
                            cd_ok, cd_reason = position_tracker.check_sl_cooldown(ident, t)
                            if not cd_ok:
                                logger.info(
                                    "SL_COOLDOWN_VETO strategy_id=%s bar=%s reason=%s",
                                    strat_id, t, cd_reason,
                                )
                                if benchmark_recorder is not None:
                                    benchmark_recorder.record_risk_blocked_signal(
                                        strategy_id=strat_id, symbol=sym, timeframe=tf, bar_time=t,
                                        side=payload.get("side"), block_reason="SL_COOLDOWN_VETO",
                                        detail=cd_reason, config_hash=cfg_hash)
                                position_tracker.mark_evaluated(ident, t)
                                continue
                            allowed, limit_reason = (
                                position_tracker.check_currency_limit(sym, payload["side"])
                                if enforce_ccy else (True, None)
                            )
                            if not allowed:
                                if benchmark_recorder is not None:
                                    benchmark_recorder.record_risk_blocked_signal(
                                        strategy_id=strat_id, symbol=sym, timeframe=tf, bar_time=t,
                                        side=payload.get("side"), block_reason="CURRENCY_LIMIT_VETO",
                                        detail=limit_reason, config_hash=cfg_hash)
                                logger.info(
                                    "CURRENCY_LIMIT_VETO strategy_id=%s bar=%s reason=%s",
                                    strat_id, t, limit_reason,
                                )
                                position_tracker.mark_evaluated(ident, t)
                                continue
                        build_order_intent(payload)
                        signals.append(payload)
                        target_risk_usd = float(st.get("risk_budget", os.environ.get("TARGET_RISK_USD", 100.0)))
                        max_units = float(st.get("max_position_size", 1.0))
                        risk_dist = float(payload.get("risk", abs(float(payload["entry"]) - float(payload["stop_loss"]))))
                        calc_units = float(min(target_risk_usd / risk_dist, max_units)) if risk_dist > 1e-12 else 1.0
                        if position_tracker:
                            position_tracker.queue_position(payload, units=calc_units, cost_price=total_cost)
                        if send_alerts:
                            send_telegram_alert(payload)
            if position_tracker:
                position_tracker.mark_evaluated(ident, t)
        if verbose:
            logger.info("Scanned [%s] through %s", strat_id, df.index[-1])
    if benchmark_recorder is not None:
        try:
            benchmark_recorder.sync()
        except Exception:
            pass
    return signals, last_times


def watch_whitelisted_strategies(
    whitelist_file: str | Path = "reports/whitelist.json",
    interval_sec: int = 30,
    send_alerts: bool = True,
    allowed_statuses: set[str] | frozenset[str] | None = None,
) -> None:
    """Continuously monitor allowed strategies. Reports truthful strategy counts and statuses."""
    runnable, reg_diag = load_and_filter_strategy_registry(
        whitelist_file,
        allowed_statuses=allowed_statuses,
    )
    logger.info(
        "Starting Stigma Registry Watch loop (interval: %ds, file: %s, runnable=%d/%d)...",
        interval_sec, whitelist_file, reg_diag["runnable_count"], reg_diag["total_entries"],
    )
    if send_alerts:
        sc = reg_diag.get("status_counts", {})
        startup_msg = (
            "🚀 <b>STIGMA QUANT ENGINE — PAPER SIMÜLASYON NÖBETÇİSİ</b> 🚀\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "📡 <b>Mod:</b> OHLC Paper Simulation (Canlı emir göndermez)\n"
            f"⏱️ <b>Tarama Periyodu:</b> Her {interval_sec} saniyede bir.\n"
            f"🛡️ <b>Çalıştırılan İzole Strateji:</b> <code>{reg_diag['runnable_count']}</code> / Toplam Kayıt: <code>{reg_diag['total_entries']}</code>\n"
            f"📊 <b>Statü Dağılımı:</b> Forward={sc.get('FORWARD_CANDIDATE', 0)}, "
            f"HistWhitelist={sc.get('HISTORICAL_WHITELIST_LEAKED_OOS', 0)}, "
            f"Discovery(Kapalı)={sc.get('DISCOVERY_CANDIDATE', 0)}, "
            f"ConfirmedEdge={sc.get('CONFIRMED_POSITIVE_EDGE', 0)}\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "🔔 <i>Simülasyon açılış/kapanış kayıtları bu kanala raporlanacaktır.</i>"
        )
        send_telegram_message(startup_msg)

    dedup = SignalDeduplicator()
    pos_tracker = LivePositionTracker()
    from stigma.benchmark_recorder import BenchmarkRecorder
    benchmark_recorder = BenchmarkRecorder() if "PYTEST_CURRENT_TEST" not in os.environ else None
    previous_bars: dict[str, str] = {}

    first_run = True
    try:
        while True:
            try:
                sigs, current_bars = scan_whitelisted_strategies(
                    whitelist_file,
                    deduplicator=dedup,
                    position_tracker=pos_tracker,
                    send_alerts=send_alerts,
                    verbose=(first_run or bool(previous_bars and current_bars != previous_bars)),
                    benchmark_recorder=benchmark_recorder,
                    allowed_statuses=allowed_statuses,
                )
                if first_run or current_bars != previous_bars:
                    first_run = False
                    previous_bars = current_bars
                    logger.info("Evaluated closed candle across %d isolated strategies. Next poll in %ds...", len(current_bars), interval_sec)
                else:
                    logger.info("Heartbeat: standing by (%ds). Waiting for next closed candle...", interval_sec)
            except Exception as exc:
                logger.error("Transient error in watch cycle: %s", exc, exc_info=True)
            time.sleep(interval_sec)
    except KeyboardInterrupt:
        logger.info("Registry Watch loop stopped by user.")


def pair_telegram_wizard(timeout_sec: int = 45, whitelist_file: str | Path = "reports/whitelist.json") -> bool:
    """Interactive wizard to pair Telegram bot and save TELEGRAM_CHAT_ID to .env."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("\n[ERROR] TELEGRAM_BOT_TOKEN is not configured in .env or environment!")
        return False

    _, reg_diag = load_and_filter_strategy_registry(whitelist_file)

    print("\n" + "=" * 80)
    print("  STIGMA QUANT ENGINE -- TELEGRAM BOT ESLESTIRME SIHIRBAZI")
    print("=" * 80)
    print("  1. Telegram uygulamanizda botunuzu acin: https://t.me/SStigma_bot")
    print("  2. Bota /start yazin veya herhangi bir mesaj gonderin.")
    print(f"  3. Botunuz gelen mesaji dinliyor (Zaman asimi: {timeout_sec} saniye)...")
    print("=" * 80 + "\n")

    start_time = time.time()
    discovered_chat_id = None
    discovered_user = None

    while time.time() - start_time < timeout_sec:
        chat_id, user_name = discover_telegram_chat_id(token, timeout_sec=2.0, save_to_env=True)
        if chat_id:
            discovered_chat_id = chat_id
            discovered_user = user_name
            break
        time.sleep(2.0)
        sys.stdout.write(".")
        sys.stdout.flush()

    print("\n")
    if not discovered_chat_id:
        print("[!] Zaman asimi! Botunuza henuz mesaj gelmedi.")
        return False

    print(f"[OK] Tebrikler {discovered_user}! Chat ID basariyla tespit edildi: {discovered_chat_id}")
    welcome_text = (
        f"✅ <b>STIGMA QUANT ENGINE — TELEGRAM BAĞLANTISI AKTİF</b> ✅\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Kullanıcı:</b> {discovered_user}\n"
        f"🆔 <b>Chat ID:</b> <code>{discovered_chat_id}</code>\n"
        f"📡 <b>İzole Çalıştırılabilir Strateji Sayısı:</b> {reg_diag['runnable_count']} (Toplam Kayıt: {reg_diag['total_entries']})\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"🔔 <i>OHLC Paper Simülasyon sinyalleri buraya iletilecektir.</i>"
    )
    sent = send_telegram_message(welcome_text, bot_token=token, chat_id=discovered_chat_id)
    print("[OK] Telegram'a onay mesaji gonderildi!" if sent else "[!] Onay mesaji gonderilemedi.")
    return True


def test_telegram_alert() -> bool:
    """Send test open and close alert messages to verify formatting and Telegram delivery."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("\n[ERROR] TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_ID bulunamadi!")
        return False

    ident = build_strategy_identity(
        symbol="USDJPY",
        timeframe="M15",
        strategy_mode="MOM_ONLY",
        macro_mode="Autonomous",
        source="MT5",
    )
    test_signal = {
        "strategy_id": ident.strategy_id,
        "symbol": "USDJPY",
        "timeframe": "M15",
        "strategy_mode": "MOM_ONLY",
        "macro_mode": "Autonomous",
        "side": "LONG",
        "entry": 149.250,
        "stop_loss": 148.800,
        "tp1": 149.850,
        "tp2": 150.400,
        "risk": 0.450,
        "max_hold_bars": 24,
        "hurst": 0.582,
        "variance_ratio": 1.145,
        "half_life": 0.0,
        "z_score": 0.12,
        "bar_time": "2026-10-20 08:30:00",
    }
    open_ok = send_telegram_alert(test_signal, bot_token=token, chat_id=chat_id)
    test_trade = {
        "strategy_id": ident.strategy_id,
        "symbol": "USDJPY",
        "timeframe": "M15",
        "strategy_mode": "MOM_ONLY",
        "side": "LONG",
        "entry": 149.250,
        "exit": 150.400,
        "tp1_exit_price": 149.850,
        "tp1_hit": True,
        "initial_risk": 0.450,
        "bars_held": 8,
        "exit_reason": "tp2",
        "gross_r": 1.98,
        "net_r": 1.91,
        "net_pnl": 88.20,
    }
    perf = LivePerformanceTracker()
    test_stats = perf.get_stats()
    close_ok = send_telegram_close_alert(test_trade, test_stats, bot_token=token, chat_id=chat_id)
    return open_ok and close_ok


def install_autostart(interval_sec: int = 30) -> bool:
    startup_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    if not startup_dir.exists():
        print(f"[ERROR] Windows Startup directory not found: {startup_dir}")
        return False

    vbs_path = startup_dir / "StigmaWatcher.vbs"
    project_dir = Path(__file__).resolve().parent
    python_exe = sys.executable
    pythonw_exe = Path(python_exe).parent / "pythonw.exe"
    runner_exe = str(pythonw_exe) if pythonw_exe.exists() else str(python_exe)
    script_path = project_dir / "run_pipeline.py"

    vbs_content = (
        'Set WshShell = CreateObject("WScript.Shell")\n'
        f'WshShell.CurrentDirectory = "{project_dir}"\n'
        f'WshShell.Run """{runner_exe}"" ""{script_path}"" --scan-whitelist --watch --interval-sec {interval_sec}", 0, False\n'
    )
    try:
        with open(vbs_path, "w", encoding="utf-8") as f:
            f.write(vbs_content)
        return True
    except Exception as exc:
        print(f"[ERROR] Otomatik baslangic kurulamadi: {exc}")
        return False


def uninstall_autostart() -> bool:
    startup_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    vbs_path = startup_dir / "StigmaWatcher.vbs"
    if vbs_path.exists():
        try:
            vbs_path.unlink()
            return True
        except Exception as exc:
            print(f"[ERROR] Kaldirma hatasi: {exc}")
            return False
    return True


def main():
    load_env_file()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    try:
        log_dir = Path(__file__).resolve().parent / "reports"
        log_dir.mkdir(parents=True, exist_ok=True)
        from logging.handlers import RotatingFileHandler
        handler = RotatingFileHandler(
            log_dir / "watcher.log",
            maxBytes=25 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
        logging.getLogger().addHandler(handler)
    except OSError:
        logger.exception("Could not initialize watcher file logging")

    p = argparse.ArgumentParser(description="Stigma Quant Engine Pipeline & Isolated Paper Scanner")
    p.add_argument("--scan-whitelist", action="store_true", help="Scan explicitly allowed strategies from registry/whitelist.json")
    p.add_argument("--watch", action="store_true", help="Run continuous monitoring loop")
    p.add_argument("--interval-sec", type=int, default=30, help="Polling interval in seconds for --watch")
    p.add_argument("--no-alerts", action="store_true", help="Run scanning without sending Telegram messages")
    p.add_argument("--whitelist-file", default="reports/whitelist.json", help="Path to strategy registry JSON")
    p.add_argument(
        "--allow-status",
        action="append",
        default=None,
        help="Explicit lifecycle status(es) permitted to run in scanner (defaults to FORWARD_CANDIDATE, HISTORICAL_WHITELIST_LEAKED_OOS, CONFIRMED_POSITIVE_EDGE)",
    )
    p.add_argument("--pair-telegram", action="store_true", help="Run Telegram bot pairing wizard")
    p.add_argument("--test-telegram", action="store_true", help="Send sample open and close alerts to Telegram")
    p.add_argument("--install-autostart", action="store_true", help="Configure Windows autostart")
    p.add_argument("--uninstall-autostart", action="store_true", help="Remove Windows autostart")
    p.add_argument("--source", choices=["csv", "mt5", "binance"], default="csv")
    p.add_argument("--file", help="CSV file with time,open,high,low,close columns")
    p.add_argument("--symbol", default="EURUSD")
    p.add_argument("--timeframe", choices=["M5", "M15", "H1"], default="M15")
    p.add_argument("--strategy-mode", choices=["OU_ONLY", "MOM_ONLY", "BOTH"], default="BOTH")
    p.add_argument(
        "--macro-mode",
        choices=["Autonomous", "EMA200_Direction", "External_Begonya_Macro"],
        default="Autonomous",
    )
    p.add_argument("--bars", type=int, default=50000)
    p.add_argument("--macro-bias", type=int, choices=[-1, 0, 1], default=0)
    p.add_argument("--macro-file", help="Path to causal Begonya macro JSON or JSONL history file")
    p.add_argument("--spread", type=float, default=0.0)
    p.add_argument("--commission", type=float, default=0.0)
    p.add_argument("--slippage", type=float, default=0.0)
    p.add_argument("--walk-forward", action="store_true", help="Run chronological train/val/oos split")
    p.add_argument("--output", default="reports/trades.csv")
    args = p.parse_args()

    if args.pair_telegram:
        pair_telegram_wizard(whitelist_file=args.whitelist_file)
        return
    if args.test_telegram:
        test_telegram_alert()
        return
    if args.install_autostart:
        install_autostart(interval_sec=args.interval_sec)
        return
    if args.uninstall_autostart:
        uninstall_autostart()
        return

    allowed_set = (
        {s.strip().upper() for s in args.allow_status if s.strip()}
        if args.allow_status
        else DEFAULT_SCANNER_ALLOWED_STATUSES
    )

    if args.scan_whitelist:
        if args.watch:
            watch_whitelisted_strategies(
                whitelist_file=args.whitelist_file,
                interval_sec=args.interval_sec,
                send_alerts=not args.no_alerts,
                allowed_statuses=allowed_set,
            )
        else:
            scan_whitelisted_strategies(
                whitelist_file=args.whitelist_file,
                send_alerts=not args.no_alerts,
                allowed_statuses=allowed_set,
            )
        return

    external_tl = None
    macro_bias = args.macro_bias
    macro_mode = args.macro_mode
    if args.macro_file:
        mf = Path(args.macro_file)
        external_tl = (
            CausalMacroTimeline.from_jsonl(mf)
            if mf.suffix.lower() == ".jsonl"
            else CausalMacroTimeline.from_single_file(mf)
        )
        macro_mode = "External_Begonya_Macro"

    if args.source == "csv":
        if not args.file:
            p.error("--file is required when source is 'csv'")
        df = pd.read_csv(args.file)
        if "time" in df.columns:
            df["time"] = pd.to_datetime(df["time"], utc=True)
            df = df.set_index("time")
    elif args.source == "mt5":
        df = fetch_mt5(args.symbol, args.timeframe, args.bars)
    else:
        df = fetch_binance(args.symbol, args.timeframe, args.bars)

    tf_norm = normalize_timeframe(timeframe=args.timeframe)
    tf_min = VALID_TIMEFRAMES[tf_norm]

    if args.walk_forward:
        wf_res = run_walk_forward(
            df,
            spread=args.spread,
            commission=args.commission,
            slippage=args.slippage,
            macro_bias=macro_bias,
            macro_mode=macro_mode,
            external_macro_timeline=external_tl,
            symbol=args.symbol,
            source=args.source.upper(),
            timeframe=tf_norm,
            timeframe_minutes=tf_min,
            strategy_mode=args.strategy_mode,
        )
        trades = wf_res.pop("all_trades")
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        trades.to_csv(out_path, index=False)
        print(json.dumps({
            "status": "COMPLETED",
            "symbol": args.symbol,
            "timeframe": tf_norm,
            "strategy_mode": args.strategy_mode,
            "macro_mode": macro_mode,
            "walk_forward": wf_res,
            "trades_file": str(out_path),
        }, indent=2))
    else:
        result = backtest(
            df,
            spread=args.spread,
            commission=args.commission,
            slippage=args.slippage,
            macro_bias=macro_bias,
            macro_mode=macro_mode,
            external_macro_timeline=external_tl,
            symbol=args.symbol,
            source=args.source.upper(),
            timeframe=tf_norm,
            timeframe_minutes=tf_min,
            strategy_mode=args.strategy_mode,
        )
        trades = result.pop("trades_frame")
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        trades.to_csv(out_path, index=False)
        print(json.dumps({
            "status": "COMPLETED",
            "symbol": args.symbol,
            "timeframe": tf_norm,
            "strategy_mode": args.strategy_mode,
            "macro_mode": macro_mode,
            "metrics": result,
            "trades_file": str(out_path),
        }, indent=2))


if __name__ == "__main__":
    main()
