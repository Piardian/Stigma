"""Run a local research backtest, walk-forward matrix, or live whitelist scanner & Telegram monitor.

Usage:
  - Standard Backtest: python run_pipeline.py --source mt5 --symbol EURUSD --timeframe M15
  - Walk-Forward Split: python run_pipeline.py --source binance --symbol BTCUSDT --walk-forward
  - Live Whitelist Scan: python run_pipeline.py --scan-whitelist
  - Live Whitelist Watch: python run_pipeline.py --scan-whitelist --watch --interval-sec 30
  - Telegram Pairing Wizard: python run_pipeline.py --pair-telegram
  - Telegram Alert Test: python run_pipeline.py --test-telegram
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
from stigma.macro_gate import load_macro_bias
logger = logging.getLogger(__name__)


def run_walk_forward(
    df: pd.DataFrame,
    *,
    spread: float = 0.0,
    commission: float = 0.0,
    slippage: float = 0.0,
    macro_bias: int = 0,
    timeframe_minutes: int = 15,
    train_ratio: float = 0.60,
    val_ratio: float = 0.20,
) -> dict:
    """Chronological, untouched 3-way split: Train (60%), Validation (20%), Out-of-Sample (20%)."""
    n = len(df)
    train_end = int(n * train_ratio)
    val_end = int(n * (train_ratio + val_ratio))

    df_train = df.iloc[:train_end]
    df_val = df.iloc[train_end:val_end]
    df_oos = df.iloc[val_end:]

    res_train = backtest(df_train, spread=spread, commission=commission, slippage=slippage, macro_bias=macro_bias, timeframe_minutes=timeframe_minutes)
    res_val = backtest(df_val, spread=spread, commission=commission, slippage=slippage, macro_bias=macro_bias, timeframe_minutes=timeframe_minutes)
    res_oos = backtest(df_oos, spread=spread, commission=commission, slippage=slippage, macro_bias=macro_bias, timeframe_minutes=timeframe_minutes)

    # Pop trades frames to avoid huge JSON output
    train_trades = res_train.pop("trades_frame")
    val_trades = res_val.pop("trades_frame")
    oos_trades = res_oos.pop("trades_frame")

    return {
        "train": res_train,
        "val": res_val,
        "oos": res_oos,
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
    whitelist_file="reports/whitelist.json", deduplicator=None,
    position_tracker=None, send_alerts=True, verbose=True, benchmark_recorder=None,
):
    """Closed-bar paper scanner. Catch up every unseen bar still in the window.

    Missing history fails closed instead of silently skipping exposure bars.
    Existing positions are never managed with the current bar's future state.
    """
    from stigma.decision import MIN_BARS, WINDOW_BARS
    path = Path(whitelist_file)
    if not path.exists():
        logger.error('Whitelist file not found: %s', path)
        return [], {}
    strategies = json.loads(path.read_text(encoding='utf-8')).get('whitelisted_strategies', [])
    # H1 Ağırlığı: H1 zaman dilimindeki kurumsal stratejilere öncelik ver
    strategies.sort(key=lambda s: 0 if str(s.get('timeframe', '')).upper() == 'H1' else 1)
    cache = {}; last_times = {}; signals = []
    from stigma.benchmark_recorder import BenchmarkRecorder
    if benchmark_recorder is None and "PYTEST_CURRENT_TEST" not in os.environ:
        benchmark_recorder = BenchmarkRecorder()
    for st in strategies:
        src, sym, tf = (st[k].upper() for k in ('source', 'symbol', 'timeframe'))
        key = (src, sym, tf)
        if key not in cache:
            try:
                bars = (fetch_binance(sym, tf, WINDOW_BARS, pause=0.02) if src == 'BINANCE'
                        else fetch_mt5(sym, tf, WINDOW_BARS))
                cache[key] = bars if bars is not None and len(bars) >= MIN_BARS else None
            except Exception:
                logger.exception('Could not fetch %s', key); cache[key] = None
        df = cache[key]
        if df is None:
            continue
        last_times[':'.join(key)] = str(df.index[-1])
        mode = st['strategy_mode']; macro = st['mode']
        session = 'binance' if src == 'BINANCE' else 'mt5'
        minutes = {'M5': 5, 'M15': 15, 'H1': 60}[tf]
        costs = st.get('cost_parameters', {})
        total_cost = sum(costs.get(k, 0.0) for k in ('spread', 'commission', 'slippage'))
        cursor = position_tracker.last_evaluated(sym, mode) if position_tracker else None
        pos = position_tracker.get_position(sym, mode) if position_tracker else None
        if cursor is None and pos:
            cursor = pos.get('last_processed_time', pos.get('signal_time', pos.get('entry_time')))
        cursor_time = pd.Timestamp(cursor) if cursor is not None else None
        if cursor_time is not None and cursor_time < df.index[0] - pd.Timedelta(minutes=minutes):
            logger.error('History gap for %s %s: refusing to skip position candles', sym, mode)
            continue
        unseen = [j for j, t in enumerate(df.index) if cursor_time is None and j == len(df)-1 or cursor_time is not None and t > cursor_time]
        if unseen and cursor is not None and unseen[0] < len(df)-1:
            # Catch-up decisions each require their own complete 350-bar
            # history; the latest 350 alone would shorten earlier windows.
            requested = WINDOW_BARS + len(unseen) - 1
            try:
                extended = (fetch_binance(sym, tf, requested, pause=0.02) if src == 'BINANCE'
                            else fetch_mt5(sym, tf, requested))
            except Exception:
                logger.exception('Could not retrieve catch-up history: %s', key)
                continue
            if extended is None or len(extended) < requested or extended.index[-1] != df.index[-1]:
                logger.error('Incomplete catch-up history: %s', key)
                continue
            df = extended
            unseen = [j for j, t in enumerate(df.index) if t > cursor_time]
        for j in unseen:
            t = df.index[j]; candle = {k: float(df[k].iloc[j]) for k in ('open','high','low','close')}
            candle['time'] = str(t)
            had_position = position_tracker is not None and position_tracker.has_position(sym, mode)
            if had_position:
                pos = position_tracker.get_position(sym, mode)
                level = atr = 0.0
                if mode == 'MOM_ONLY' or pos.get('regime') == 'KALMAN_MOMENTUM':
                    if j < MIN_BARS:
                        logger.error('Insufficient prior history for causal trailing: %s', key)
                        break
                    prior = evaluate_live_entry(df.iloc[:j], cost_price=total_cost,
                        strategy_mode=mode, session_type=session, timeframe_minutes=minutes)
                    level, atr = prior['kalman_level'], prior['atr']
                _, weekend = check_session_rules(t, session)
                closed, stats = position_tracker.update_candle(sym, mode, candle,
                    kalman_level=level, atr=atr, should_weekend_close=weekend)
                if closed is not None and send_alerts:
                    send_telegram_close_alert(closed, stats)
            else:
                if j + 1 < MIN_BARS:
                    logger.error('Insufficient decision history during catch-up: %s', key)
                    break
                d = evaluate_live_entry(df.iloc[:j+1], cost_price=total_cost,
                    strategy_mode=mode, macro_bias='dynamic' if macro == 'Begonya_Macro' else 0,
                    session_type=session, timeframe_minutes=minutes)
                logger.info('ENTRY_DECISION symbol=%s mode=%s bar=%s signal=%s reason=%s',
                    sym, mode, t, d.get('signal') is not None,
                    d.get('reason', d.get('veto', 'NO_SIGNAL' if d.get('signal') is None else 'SIGNAL')))
                try:
                    benchmark_recorder.record_evaluation(sym, tf, mode, macro, t, d)
                except Exception:
                    pass
                if d['signal'] is not None:
                    payload = {**d['signal'], 'symbol':sym, 'timeframe':tf,
                        'source':src, 'strategy_mode':mode, 'macro_mode':macro, 'bar_time':str(t),
                        'signal_id':f"{src}:{sym}:{tf}:{mode}:{macro}:{t.isoformat()}:{d['signal'].get('side', 'NA')}",
                        'z_score':d['z_score'], 'regime':d['regime']['label']}
                    is_new = deduplicator is None or deduplicator.should_emit(sym, mode, str(t))
                    if is_new:
                        if position_tracker:
                            cd_ok, cd_reason = position_tracker.check_sl_cooldown(sym, mode, t)
                            if not cd_ok:
                                logger.info('SL_COOLDOWN_VETO symbol=%s mode=%s bar=%s reason=%s',
                                            sym, mode, t, cd_reason)
                                position_tracker.mark_evaluated(sym, mode, t)
                                continue
                            allowed, limit_reason = position_tracker.check_currency_limit(sym, payload['side'])
                            if not allowed:
                                logger.info('CURRENCY_LIMIT_VETO symbol=%s mode=%s bar=%s reason=%s',
                                            sym, mode, t, limit_reason)
                                position_tracker.mark_evaluated(sym, mode, t)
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
                position_tracker.mark_evaluated(sym, mode, t)
        if verbose:
            logger.info('Scanned %s %s %s through %s', sym, tf, mode, df.index[-1])
    try:
        benchmark_recorder.sync()
    except Exception:
        pass
    return signals, last_times


def watch_whitelisted_strategies(
    whitelist_file: str | Path = "reports/whitelist.json",
    interval_sec: int = 30,
    send_alerts: bool = True,
) -> None:
    """Continuously monitor whitelisted strategies. Re-scans silently on each new closed bar."""
    logger.info("Starting Stigma Whitelist Watch loop (interval: %ds, whitelist: %s)...", interval_sec, whitelist_file)
    if send_alerts:
        startup_msg = (
            "🚀 <b>STIGMA QUANT ENGINE — NÖBETÇİ AKTİF</b> 🚀\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "📡 <b>Durum:</b> Arka plan canlı piyasa nöbetçisi devrede.\n"
            f"⏱️ <b>Tarama Periyodu:</b> Her {interval_sec} saniyede bir.\n"
            "🛡️ <b>İzlenen Stratejiler:</b> 6 Onaylı Whitelist Stratejisi.\n"
            "━━━━━━━━━━━━━━━━━━━\n"
            "🔔 <i>Açılan/kapanan işlemler bu kanala anlık olarak raporlanacaktır.</i>"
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
                # Verbose on first run, or when we expect new bars
                sigs, current_bars = scan_whitelisted_strategies(
                    whitelist_file,
                    deduplicator=dedup,
                    position_tracker=pos_tracker,
                    send_alerts=send_alerts,
                    verbose=(first_run or bool(previous_bars and current_bars != previous_bars)),
                    benchmark_recorder=benchmark_recorder,
                )
                if first_run or current_bars != previous_bars:
                    first_run = False
                    previous_bars = current_bars
                    logger.info("Evaluated closed candle across %d assets. Next poll in %ds...", len(current_bars), interval_sec)
                else:
                    logger.info("Heartbeat: standing by (%ds). Waiting for next closed candle...", interval_sec)

            except Exception as exc:
                logger.error("Transient error in watch cycle: %s", exc, exc_info=True)

            time.sleep(interval_sec)

    except KeyboardInterrupt:
        logger.info("Whitelist Watch loop stopped by user.")

def pair_telegram_wizard(timeout_sec: int = 45) -> bool:
    """Interactive wizard to pair Telegram bot and save TELEGRAM_CHAT_ID to .env."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        print("\n[ERROR] TELEGRAM_BOT_TOKEN is not configured in .env or environment!")
        return False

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
        print("    Lutfen https://t.me/SStigma_bot adresine girip /start gonderdikten sonra komutu tekrar calistirin.")
        return False

    print(f"[OK] Tebrikler {discovered_user}! Chat ID basariyla tespit edildi: {discovered_chat_id}")
    print("[OK] .env dosyasina TELEGRAM_CHAT_ID kaydedildi.")

    welcome_text = (
        f"✅ <b>STIGMA QUANT ENGINE — TELEGRAM BAĞLANTISI AKTİF</b> ✅\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Kullanıcı:</b> {discovered_user}\n"
        f"🆔 <b>Chat ID:</b> <code>{discovered_chat_id}</code>\n"
        f"📡 <b>Aktif Whitelist:</b> 6 Kurumsal Strateji\n"
        f"━━━━━━━━━━━━━━━━━━━\n"
        f"🔔 <i>Açılan ve kapanan tüm kurumsal işlemler buraya anlık olarak iletilecektir.</i>\n"
        f"<i>Kapanış mesajlarında Net PnL, Net R, Komisyon Sonrası Net R ve SL/TP sayacı yer alacaktır.</i>"
    )
    sent = send_telegram_message(welcome_text, bot_token=token, chat_id=discovered_chat_id)
    if sent:
        print("[OK] Telegram'a onay mesaji gonderildi!")
    else:
        print("[!] Onay mesaji gonderilemedi.")
    print("=" * 80 + "\n")
    return True

def test_telegram_alert() -> bool:
    """Send test open and close alert messages to verify formatting and Telegram delivery."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("\n[ERROR] TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_ID bulunamadi!")
        print("Lutfen once 'python run_pipeline.py --pair-telegram' calistirin.\n")
        return False

    print("\n[*] Telegram'a ornek ISLEM ACILIS mesaji gonderiliyor...")
    test_signal = {
        "symbol": "USDJPY",
        "timeframe": "M15",
        "strategy_mode": "MOM_ONLY",
        "macro_mode": "Begonya_Macro",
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
    print(f"[{'OK' if open_ok else 'FAIL'}] Acilis mesaji: {open_ok}")

    print("[*] Telegram'a ornek ISLEM KAPANIS (Net PnL, Net R, SL/TP Sayaci) mesaji gonderiliyor...")
    test_trade = {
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
    if test_stats["total_trades"] == 0:
        test_stats.update({
            "total_trades": 1,
            "tp_count": 1,
            "sl_count": 0,
            "breakeven_count": 0,
            "win_rate": 100.0,
            "cumulative_net_r": 1.91,
            "cumulative_net_pnl": 88.20,
        })
    close_ok = send_telegram_close_alert(test_trade, test_stats, bot_token=token, chat_id=chat_id)
    print(f"[{'OK' if close_ok else 'FAIL'}] Kapanis mesaji: {close_ok}\n")
    return open_ok and close_ok

def install_autostart(interval_sec: int = 30) -> bool:
    """Create a Windows Startup VBScript that launches Stigma watcher silently on login."""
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
        print("\n" + "=" * 80)
        print("  STIGMA QUANT ENGINE -- OTOMATIK BASLANGIC KURULDU")
        print("=" * 80)
        print(f"  [OK] Windows Baslangic Dosyasi: {vbs_path}")
        print(f"  [OK] Calistirilacak: pythonw.exe (Sessiz arka plan, CMD penceresi acilmaz)")
        print(f"  [OK] Interval: Her {interval_sec} saniyede bir canli piyasa taramasi")
        print("  [OK] Bilgisayariniz her acildiginda Stigma Watcher otomatik baslayacak!")
        print("=" * 80 + "\n")
        return True
    except Exception as exc:
        print(f"[ERROR] Otomatik baslangic kurulamadi: {exc}")
        return False

def uninstall_autostart() -> bool:
    """Remove Stigma watcher from Windows Startup."""
    startup_dir = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
    vbs_path = startup_dir / "StigmaWatcher.vbs"
    if vbs_path.exists():
        try:
            vbs_path.unlink()
            print("\n[OK] Stigma Watcher Windows baslangicindan basariyla kaldirildi.\n")
            return True
        except Exception as exc:
            print(f"[ERROR] Kaldirma hatasi: {exc}")
            return False
    else:
        print("\n[*] Otomatik baslangic zaten yuklu degil.\n")
        return True

def main():
    load_env_file()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    # Keep persistent CLI/watcher logging without modifying files on import.
    try:
        log_dir = Path(__file__).resolve().parent / 'reports'
        log_dir.mkdir(parents=True, exist_ok=True)
        from logging.handlers import RotatingFileHandler
        handler = RotatingFileHandler(
            log_dir / 'watcher.log', maxBytes=25 * 1024 * 1024,
            backupCount=5, encoding='utf-8',
        )
        handler.setFormatter(logging.Formatter('%(asctime)s [%(levelname)s] %(message)s'))
        logging.getLogger().addHandler(handler)
    except OSError:
        logger.exception('Could not initialize watcher file logging')
    p = argparse.ArgumentParser(description="Stigma Quant Engine Pipeline & Live Whitelist Runner")
    p.add_argument("--scan-whitelist", action="store_true", help="Scan all approved strategies from whitelist.json")
    p.add_argument("--watch", action="store_true", help="Run continuous monitoring loop for whitelisted strategies")
    p.add_argument("--interval-sec", type=int, default=30, help="Polling interval in seconds for --watch")
    p.add_argument("--no-alerts", action="store_true", help="Run whitelist scanning without sending Telegram messages")
    p.add_argument("--whitelist-file", default="reports/whitelist.json", help="Path to whitelist.json")
    p.add_argument("--pair-telegram", action="store_true", help="Run Telegram bot pairing wizard to detect chat_id")
    p.add_argument("--test-telegram", action="store_true", help="Send sample open and close alerts to Telegram")
    p.add_argument("--install-autostart", action="store_true", help="Configure Windows to start watcher automatically on PC boot")
    p.add_argument("--uninstall-autostart", action="store_true", help="Remove Stigma watcher from Windows startup")
    p.add_argument("--source", choices=["csv", "mt5", "binance"], default="csv")
    p.add_argument("--file", help="CSV file with time,open,high,low,close columns")
    p.add_argument("--symbol", default="EURUSD")
    p.add_argument("--timeframe", choices=["M5", "M15", "H1"], default="M15")
    p.add_argument("--bars", type=int, default=50000)
    p.add_argument("--macro-bias", type=int, choices=[-1, 0, 1], default=0)
    p.add_argument("--macro-file", help="Path to Begonya macro JSON file")
    p.add_argument("--spread", type=float, default=0.0)
    p.add_argument("--commission", type=float, default=0.0)
    p.add_argument("--slippage", type=float, default=0.0)
    p.add_argument("--walk-forward", action="store_true", help="Run chronological train/val/oos split")
    p.add_argument("--output", default="reports/trades.csv")
    args = p.parse_args()

    # Mode 0: Telegram Utilities
    if args.pair_telegram:
        pair_telegram_wizard()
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

    # Mode 1: Whitelist Scan or Watch
    if args.scan_whitelist:
        if args.watch:
            watch_whitelisted_strategies(
                whitelist_file=args.whitelist_file,
                interval_sec=args.interval_sec,
                send_alerts=not args.no_alerts,
            )
        else:
            scan_whitelisted_strategies(
                whitelist_file=args.whitelist_file,
                send_alerts=not args.no_alerts,
            )
        return

    # Mode 2: Standard Backtest or Walk-Forward Split
    if args.macro_file:
        macro_bias = load_macro_bias(args.macro_file, autonomous=False)
        logger.info("Loaded macro bias %d from %s", macro_bias, args.macro_file)
    else:
        macro_bias = args.macro_bias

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

    tf_min = 5 if args.timeframe == "M5" else (60 if args.timeframe == "H1" else 15)

    if args.walk_forward:
        wf_res = run_walk_forward(
            df,
            spread=args.spread,
            commission=args.commission,
            slippage=args.slippage,
            macro_bias=macro_bias,
            timeframe_minutes=tf_min,
        )
        trades = wf_res.pop("all_trades")
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        trades.to_csv(out_path, index=False)
        print(json.dumps({
            "status": "COMPLETED",
            "symbol": args.symbol,
            "timeframe": args.timeframe,
            "macro_bias": macro_bias,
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
            timeframe_minutes=tf_min,
        )
        trades = result.pop("trades_frame")
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        trades.to_csv(out_path, index=False)
        print(json.dumps({
            "status": "COMPLETED",
            "symbol": args.symbol,
            "timeframe": args.timeframe,
            "macro_bias": macro_bias,
            "metrics": result,
            "trades_file": str(out_path),
        }, indent=2))

if __name__ == "__main__":
    main()
