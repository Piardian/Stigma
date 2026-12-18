"""Execution Notifier, Live Position Tracking & Telegram Alert Engine for Stigma Quant Engine.

Phase 1 Integrity & Isolation Upgrades:
- Unique Strategy Identity (`strategy_id`) across `SignalDeduplicator`, `LivePositionTracker`,
  cursors (`live_positions.cursors.json`), SL cooldowns (`live_positions.cooldowns.json`),
  and `LivePerformanceTracker` (`performance_tracker.json`).
- Legacy 2-part keys (`SYMBOL:STRATEGY_MODE`) in persisted JSON files are automatically
  quarantined into `.quarantine.json` sidecars on load so ambiguous pre-Phase-1 entries
  never block or collide with isolated strategies, without deleting historical data.
- Schema v3 closed-trade records store full attribution (`strategy_id`, `symbol`, `timeframe`,
  `strategy_mode`, `macro_mode`, `config_hash`, `entry_time`, `exit_time`, `gross_r`, `net_r`,
  `exit_reason`, `execution_model="OHLC_PAPER_SIMULATION"`), while preserving legacy v1/v2
  records untouched without fabricating missing fields.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import logging
import os
import time
from pathlib import Path
from typing import Any
import urllib.parse
import urllib.request

from stigma.config import load_research_config
from stigma.strategy_identity import (
    StrategyIdentity,
    build_strategy_identity,
    is_canonical_strategy_id,
    strategy_identity_from_mapping,
    VALID_TIMEFRAMES,
)

_TRT_TZ = timezone(timedelta(hours=3))

logger = logging.getLogger("execution_notifier")

# Default paths
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = PROJECT_ROOT / ".env"
PERFORMANCE_TRACKER_PATH = PROJECT_ROOT / "reports" / "performance_tracker.json"
LIVE_POSITIONS_PATH = PROJECT_ROOT / "reports" / "live_positions.json"


def load_env_file(env_file: Path | str | None = None) -> dict[str, str]:
    """Parse key=value pairs from .env and inject into os.environ if not already set."""
    path = Path(env_file) if env_file else ENV_PATH
    loaded: dict[str, str] = {}
    if not path.exists():
        return loaded

    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip("'\"")
                if k:
                    loaded[k] = v
                    if k not in os.environ or not os.environ[k]:
                        os.environ[k] = v
    except Exception as exc:
        logger.warning("Could not read .env file at %s: %s", path, exc)
    return loaded


# Auto-load on import
load_env_file()


def save_env_var(key: str, value: str, env_file: Path | str | None = None) -> None:
    """Safely append or update a key=value pair in .env file."""
    path = Path(env_file) if env_file else ENV_PATH
    lines: list[str] = []
    found = False

    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()
        except Exception:
            lines = []

    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith(f"{key}=") or stripped.startswith(f"{key} ="):
            new_lines.append(f"{key}={value}\n")
            found = True
        else:
            new_lines.append(line)

    if not found:
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines[-1] += "\n"
        new_lines.append(f"{key}={value}\n")

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.writelines(new_lines)
        os.environ[key] = value
        logger.info("Saved %s to %s", key, path)
    except Exception as exc:
        logger.error("Failed to save %s to %s: %s", key, path, exc)


def discover_telegram_chat_id(
    bot_token: str | None = None,
    timeout_sec: float = 3.0,
    save_to_env: bool = True,
) -> tuple[str | None, str | None]:
    """Query Telegram getUpdates to auto-discover user chat_id and username."""
    token = bot_token or os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        return None, None

    url = f"https://api.telegram.org/bot{token}/getUpdates"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if not data.get("ok"):
                return None, None
            results = data.get("result", [])
            if not results:
                return None, None

            for upd in reversed(results):
                msg = upd.get("message") or upd.get("channel_post") or upd.get("my_chat_member")
                if msg and "chat" in msg:
                    chat_id = str(msg["chat"]["id"])
                    user_name = msg["chat"].get("first_name") or msg["chat"].get("title") or msg["chat"].get("username", "Trader")
                    if save_to_env:
                        save_env_var("TELEGRAM_CHAT_ID", chat_id)
                    return chat_id, user_name
    except Exception as exc:
        logger.debug("getUpdates error: %s", exc)
    return None, None


def resolve_tracker_identity_key(
    symbol_or_identity: str | StrategyIdentity | dict[str, Any],
    strategy_mode: str | None = None,
    *,
    timeframe: str | None = None,
    macro_mode: str = "Autonomous",
    source: str = "LOCAL",
    model_version: str | None = None,
    config_hash: str | None = None,
) -> str:
    """Resolve a canonical 6-part strategy_id key from flexible arguments.

    Accepts:
      1. A `StrategyIdentity` instance
      2. A canonical 6-part `strategy_id` string
      3. A strategy/signal dictionary containing `strategy_id` or (`symbol`, `timeframe`, `strategy_mode`, ...)
      4. Explicit `(symbol, strategy_mode, timeframe=..., macro_mode=..., ...)`
    Note: Legacy 2-arg calls `(symbol, strategy_mode)` without `timeframe` default `timeframe='M15'` ONLY
    when called by legacy tests that did not specify a timeframe; scanner/pipeline ALWAYS passes full StrategyIdentity.
    """
    if isinstance(symbol_or_identity, StrategyIdentity):
        return symbol_or_identity.strategy_id
    if isinstance(symbol_or_identity, dict):
        if symbol_or_identity.get("strategy_id") and is_canonical_strategy_id(str(symbol_or_identity["strategy_id"])):
            return str(symbol_or_identity["strategy_id"])
        return strategy_identity_from_mapping(
            symbol_or_identity,
            default_source=source,
            default_timeframe=timeframe or "M15",
            default_macro_mode=macro_mode,
            model_version=model_version,
            config_hash=config_hash,
        ).strategy_id
    if isinstance(symbol_or_identity, str) and strategy_mode is None and is_canonical_strategy_id(symbol_or_identity):
        return symbol_or_identity
    if strategy_mode is None:
        raise ValueError(
            f"Cannot resolve strategy identity from non-canonical string '{symbol_or_identity}' without strategy_mode"
        )
    eff_tf = timeframe if timeframe is not None else "M15"
    return build_strategy_identity(
        symbol=str(symbol_or_identity),
        timeframe=eff_tf,
        strategy_mode=strategy_mode,
        macro_mode=macro_mode,
        source=source,
        model_version=model_version,
        config_hash=config_hash,
    ).strategy_id


class SignalDeduplicator:
    """Prevents duplicate alerts using unique canonical strategy_id + closed bar_time."""

    def __init__(self) -> None:
        self._seen: set[str] = set()

    def _make_key(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode_or_bar_time: Any = None,
        bar_time: Any = None,
        *,
        timeframe: str | None = None,
        macro_mode: str = "Autonomous",
        source: str = "LOCAL",
        model_version: str | None = None,
        config_hash: str | None = None,
    ) -> str:
        # Support both:
        #   dedup.should_emit(strategy_identity, bar_time)
        # and legacy/explicit:
        #   dedup.should_emit(symbol, strategy_mode, bar_time, timeframe=..., macro_mode=...)
        if bar_time is None and (
            isinstance(symbol_or_identity, (StrategyIdentity, dict))
            or (isinstance(symbol_or_identity, str) and is_canonical_strategy_id(symbol_or_identity))
        ):
            strat_id = resolve_tracker_identity_key(symbol_or_identity)
            t_str = str(strategy_mode_or_bar_time).strip()
        else:
            strat_id = resolve_tracker_identity_key(
                symbol_or_identity,
                str(strategy_mode_or_bar_time),
                timeframe=timeframe,
                macro_mode=macro_mode,
                source=source,
                model_version=model_version,
                config_hash=config_hash,
            )
            t_str = str(bar_time).strip()
        return f"{strat_id}|{t_str}"

    def is_duplicate(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode_or_bar_time: Any = None,
        bar_time: Any = None,
        **kwargs: Any,
    ) -> bool:
        key = self._make_key(symbol_or_identity, strategy_mode_or_bar_time, bar_time, **kwargs)
        return key in self._seen

    def record(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode_or_bar_time: Any = None,
        bar_time: Any = None,
        **kwargs: Any,
    ) -> None:
        key = self._make_key(symbol_or_identity, strategy_mode_or_bar_time, bar_time, **kwargs)
        self._seen.add(key)

    def should_emit(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode_or_bar_time: Any = None,
        bar_time: Any = None,
        **kwargs: Any,
    ) -> bool:
        """Atomic check-and-record: returns True if signal is new and records it."""
        key = self._make_key(symbol_or_identity, strategy_mode_or_bar_time, bar_time, **kwargs)
        if key in self._seen:
            return False
        self._seen.add(key)
        return True

    def clear(self) -> None:
        self._seen.clear()


def format_trade_open_message(signal: dict[str, Any], stats: dict[str, Any] | None = None) -> str:
    """Format quant entry signal payload into a paper simulation Telegram open alert."""
    sym = signal.get("symbol", "UNKNOWN")
    tf = signal.get("timeframe", "UNKNOWN")
    side = signal.get("side", "NEUTRAL")
    strat = signal.get("strategy_mode", signal.get("regime", "UNKNOWN"))
    macro = signal.get("macro_mode", "Autonomous")
    strat_id = signal.get("strategy_id", "UNSPECIFIED")
    h = signal.get("hurst", float("nan"))
    vr = signal.get("variance_ratio", float("nan"))
    hl = signal.get("half_life", float("nan"))
    zk = signal.get("z_score", float("nan"))
    entry = signal.get("entry", 0.0)
    sl = signal.get("stop_loss", 0.0)
    tp1 = signal.get("tp1", 0.0)
    tp2 = signal.get("tp2", 0.0)
    risk = signal.get("risk", abs(entry - sl) if sl > 0 else 0.0)
    time_stop = signal.get("max_hold_bars", signal.get("dynamic_time_stop", 24))
    bar_time = signal.get("bar_time", signal.get("time", "N/A"))

    side_label = "LONG (ALIS)" if side == "LONG" else ("SHORT (SATIS)" if side == "SHORT" else side)
    hl_str = f"{hl:.1f} bars" if (hl is not None and hl == hl) else "N/A"

    stats_block = ""
    if stats:
        sc = compute_monthly_and_alltime_stats(stats)
        m_r_pref = "+" if sc["month_net_r"] >= 0 else ""
        m_p_pref = "+" if sc["month_net_pnl"] >= 0 else ""
        a_r_pref = "+" if sc["all_net_r"] >= 0 else ""
        a_p_pref = "+" if sc["all_net_pnl"] >= 0 else ""
        stats_block = (
            f"\n<b>AYLIK PERFORMANS ({sc['month']} | OHLC Simulasyon):</b>\n"
            f" <b>TP:</b> <code>{sc['month_tp']}</code> | <b>SL:</b> <code>{sc['month_sl']}</code> | <b>BE:</b> <code>{sc['month_be']}</code>\n"
            f" <b>Kazanma (Ay):</b> <code>%{sc['month_win_rate']:.1f}</code> | <b>Net R:</b> <code>{m_r_pref}{sc['month_net_r']:.2f} R</code> | <code>{m_p_pref}{sc['month_net_pnl']:.2f} USD</code>\n"
            f" <b>Genel Toplam:</b> <code>{sc['all_tp']} TP</code> / <code>{sc['all_sl']} SL</code> / <code>{sc['all_be']} BE</code> (%{sc['all_win_rate']:.1f}) | <code>{a_r_pref}{sc['all_net_r']:.2f} R</code> | <code>{a_p_pref}{sc['all_net_pnl']:.2f} USD</code>\n"
        )

    msg = (
        f"<b>STIGMA QUANT - PAPER SIMULASYON SINYALI</b>\n"
        f"-------------------\n"
        f"<b>Varlik:</b> {sym} ({tf})\n"
        f"<b>Strateji:</b> {strat} | {macro}\n"
        f"<b>Kimlik:</b> <code>{strat_id}</code>\n"
        f"<b>Yon:</b> {side_label}\n"
        f"<b>Bar Zamani:</b> {bar_time} UTC\n\n"
        f"<b>Islem ve Risk Seviyeleri:</b>\n"
        f" - Giris Fiyati: <code>{entry:.5f}</code>\n"
        f" - Stop Loss (SL): <code>{sl:.5f}</code>\n"
        f" - Hedef 1 (TP1 - %50): <code>{tp1:.5f}</code>\n"
        f" - Hedef 2 (TP2 - %50): <code>{tp2:.5f}</code>\n"
        f" - 1.0 R Risk Mesafesi: <code>{risk:.5f}</code>\n"
        f" - Dinamik Zaman Stopu: <code>{time_stop} bar</code>\n\n"
        f"<b>Ekonometrik Dogrulama:</b>\n"
        f" - Hurst Exponent (H): <code>{h:.3f}</code>\n"
        f" - Variance Ratio (VR): <code>{vr:.3f}</code>\n"
        f" - O-U Half-Life: <code>{hl_str}</code>\n"
        f" - Kalman Z-Score (Z_K): <code>{zk:.2f}</code>\n"
        f"{stats_block}"
        f"-------------------\n"
        f"<i>Mod: OHLC_PAPER_SIMULATION (Gercek Broker Dolumu Degildir)</i>"
    )
    return msg


# Backward compatibility
format_telegram_message = format_trade_open_message


def format_trade_close_message(trade: dict[str, Any], stats: dict[str, Any]) -> str:
    """Format trade close payload clearly distinguishing OHLC paper simulation from broker fills."""
    sym = trade.get("symbol", "UNKNOWN")
    tf = trade.get("timeframe", "UNKNOWN")
    side = trade.get("side", "LONG")
    strat = trade.get("strategy_mode", "OU_ONLY")
    strat_id = trade.get("strategy_id", "UNSPECIFIED")
    entry = trade.get("entry", 0.0)
    exit_p = trade.get("exit", 0.0)
    tp1_exit = trade.get("tp1_exit_price")
    tp1_hit = trade.get("tp1_hit", False)
    risk = trade.get("initial_risk", 1.0)
    bars_held = trade.get("bars_held", trade.get("bars", 0))
    reason = trade.get("exit_reason", "exit")

    net_pnl = trade.get("net_pnl", 0.0)
    gross_r = trade.get("gross_r", trade.get("return_r", 0.0))
    net_r = trade.get("net_r", trade.get("return_r", 0.0))

    reason_map = {
        "tp2": "HEDEF 2 (TP2) ALINDI - Tam Hedef Kapatildi",
        "gap_tp2": "HEDEF 2 (TP2) GAP ILE ALINDI",
        "breakeven_stop": "BASABAS (BREAKEVEN) STOP - TP1 Kari Korundu",
        "breakeven_gap_stop": "BASABAS GAP STOP - TP1 Kari Korundu",
        "stop": "STOP LOSS CALISTI",
        "gap_stop": "GAP ILE STOP LOSS CALISTI",
        "trailing_stop": "KALMAN IZ SUREN STOP (Trailing Stop)",
        "runner_trail_stop": "RUNNER IZ SUREN STOP - Trend Zirvesinde Kar Realize Edildi",
        "runner_time_stop": "RUNNER ZAMAN STOPU - Maksimum Trend Suresi Doldu",
        "time_stop": "DINAMIK ZAMAN STOPU - Maksimum Bar Vadesi Doldu",
        "weekend_close": "HAFTA SONU RISK KORUMASI - Cuma Seans Sonu",
    }
    reason_text = reason_map.get(str(reason).lower(), str(reason).upper())

    pnl_prefix = "+" if net_pnl >= 0 else ""
    gross_r_prefix = "+" if gross_r >= 0 else ""
    net_r_prefix = "+" if net_r >= 0 else ""

    sc = compute_monthly_and_alltime_stats(stats)
    m_r_prefix = "+" if sc["month_net_r"] >= 0 else ""
    m_pnl_prefix = "+" if sc["month_net_pnl"] >= 0 else ""
    cum_r_prefix = "+" if sc["all_net_r"] >= 0 else ""
    cum_pnl_prefix = "+" if sc["all_net_pnl"] >= 0 else ""

    tp1_detail = f" - TP1 Cikis (%50): <code>{tp1_exit:.5f}</code>\n" if (tp1_hit and tp1_exit) else ""

    msg = (
        f"<b>STIGMA QUANT - PAPER SIMULASYON KAPANDI</b>\n"
        f"-------------------\n"
        f"<b>Varlik:</b> {sym} ({tf})\n"
        f"<b>Strateji:</b> {strat}\n"
        f"<b>Kimlik:</b> <code>{strat_id}</code>\n"
        f"<b>Yon:</b> {'LONG' if side == 'LONG' else 'SHORT'}\n"
        f"<b>Kapanis Nedeni:</b> {reason_text}\n"
        f"<b>Pozisyon Suresi:</b> {bars_held} bar\n\n"
        f"<b>Fiyat Ozeti (OHLC Simulasyon):</b>\n"
        f" - Giris Fiyati: <code>{entry:.5f}</code>\n"
        f"{tp1_detail}"
        f" - Nihai Cikis Fiyati: <code>{exit_p:.5f}</code>\n"
        f" - 1.0 R Risk Mesafesi: <code>{risk:.5f}</code>\n\n"
        f"<b>SIMULASYON GETIRISI (PNL & R):</b>\n"
        f" - <b>Net PnL:</b> <code>{pnl_prefix}{net_pnl:.2f} USD</code>\n"
        f" - <b>Brut R (Komisyonsuz):</b> <code>{gross_r_prefix}{gross_r:.2f} R</code>\n"
        f" - <b>Maliyet Sonrasi Net R:</b> <code>{net_r_prefix}{net_r:.2f} R</code>\n\n"
        f"<b>AYLIK KARNE ({sc['month']} | Ayin 1'inden Bugune):</b>\n"
        f" <b>TP:</b> <code>{sc['month_tp']}</code> | <b>SL:</b> <code>{sc['month_sl']}</code> | <b>BE:</b> <code>{sc['month_be']}</code> ({sc['month_total']} islem)\n"
        f" <b>Kazanma Orani (Ay):</b> <code>%{sc['month_win_rate']:.1f}</code>\n"
        f" <b>Aylik Net R / Kar:</b> <code>{m_r_prefix}{sc['month_net_r']:.2f} R</code> | <code>{m_pnl_prefix}{sc['month_net_pnl']:.2f} USD</code>\n\n"
        f"<b>GENEL TOPLAM (TUM ZAMANLAR):</b>\n"
        f" <b>Genel TP:</b> <code>{sc['all_tp']}</code> | <b>Genel SL:</b> <code>{sc['all_sl']}</code> | <b>BE:</b> <code>{sc['all_be']}</code> (%{sc['all_win_rate']:.1f} | {sc['all_total']} islem)\n"
        f" <b>Genel Net R / Kar:</b> <code>{cum_r_prefix}{sc['all_net_r']:.2f} R</code> | <code>{cum_pnl_prefix}{sc['all_net_pnl']:.2f} USD</code>\n"
        f"-------------------\n"
        f"<i>Mod: OHLC_PAPER_SIMULATION (Gercek Broker Dolumu Degildir)</i>"
    )
    return msg


def _stigma_hist_month_trt(item: dict[str, Any]) -> str:
    raw = str(item.get("exit_time") or item.get("time") or item.get("entry_time") or "").strip()
    if not raw:
        return ""
    try:
        txt = raw.replace("Z", "+00:00").replace(" ", "T")
        dt = datetime.fromisoformat(txt)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(_TRT_TZ).strftime("%Y-%m")
    except Exception:
        return raw[:7]


def compute_monthly_and_alltime_stats(stats: dict[str, Any], target_month: str | None = None) -> dict[str, Any]:
    """Compute monthly (reset 1st of month in TRT) and all-time Stigma counters without deleting history."""
    if target_month is None:
        target_month = datetime.now(_TRT_TZ).strftime("%Y-%m")

    history = stats.get("history") or []
    m_tp = m_sl = m_be = 0
    m_net_r = 0.0
    m_net_pnl = 0.0

    for item in history:
        if _stigma_hist_month_trt(item) != target_month:
            continue
        net_r = float(item.get("net_r", 0.0))
        gross_r = float(item.get("gross_r", net_r))
        net_pnl = float(item.get("net_pnl", 0.0))
        reason = str(item.get("exit_reason", "")).lower()
        if "tp2" in reason or "runner" in reason or net_r > 0.05:
            m_tp += 1
        elif "breakeven" in reason or abs(gross_r) <= 0.05:
            m_be += 1
        elif ("stop" in reason and "time_stop" not in reason and "trailing" not in reason) or net_r < -0.05:
            m_sl += 1
        else:
            m_be += 1
        m_net_r += net_r
        m_net_pnl += net_pnl

    m_tot = m_tp + m_sl + m_be
    m_wr = round((m_tp / m_tot * 100.0), 1) if m_tot > 0 else 0.0

    all_tp = int(stats.get("tp_count", 0))
    all_sl = int(stats.get("sl_count", 0))
    all_be = int(stats.get("breakeven_count", 0))
    all_tot = int(stats.get("total_trades", all_tp + all_sl + all_be))
    all_wr = float(stats.get("win_rate", (all_tp / all_tot * 100.0) if all_tot > 0 else 0.0))

    return {
        "month": target_month,
        "month_total": m_tot,
        "month_tp": m_tp,
        "month_sl": m_sl,
        "month_be": m_be,
        "month_win_rate": m_wr,
        "month_net_r": round(m_net_r, 2),
        "month_net_pnl": round(m_net_pnl, 2),
        "all_total": all_tot,
        "all_tp": all_tp,
        "all_sl": all_sl,
        "all_be": all_be,
        "all_win_rate": round(all_wr, 1),
        "all_net_r": round(float(stats.get("cumulative_net_r", 0.0)), 2),
        "all_net_pnl": round(float(stats.get("cumulative_net_pnl", 0.0)), 2),
    }


def send_telegram_message(
    text: str,
    bot_token: str | None = None,
    chat_id: str | None = None,
    timeout_sec: float = 5.0,
) -> bool:
    """Send arbitrary HTML message to Telegram API. Fails closed / logs gracefully."""
    token = bot_token if bot_token is not None else os.environ.get("TELEGRAM_BOT_TOKEN")
    chat = chat_id if chat_id is not None else os.environ.get("TELEGRAM_CHAT_ID")

    if token and not chat:
        chat, _ = discover_telegram_chat_id(token, timeout_sec=2.0)

    if not token or not chat:
        logger.info("Telegram notification skipped (TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not configured).")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            if resp.status == 200:
                return True
            logger.warning("Telegram API returned non-200 status: %d", resp.status)
            return False
    except Exception as exc:
        logger.error("Failed to send Telegram message: %s", exc)
        return False


def send_telegram_alert(
    signal: dict[str, Any],
    stats: dict[str, Any] | None = None,
    bot_token: str | None = None,
    chat_id: str | None = None,
    timeout_sec: float = 5.0,
) -> bool:
    """Dispatch trade entry message to Telegram."""
    if stats is None:
        try:
            stats = LivePerformanceTracker().get_stats()
        except Exception:
            stats = None
    text = format_trade_open_message(signal, stats=stats)
    success = send_telegram_message(text, bot_token=bot_token, chat_id=chat_id, timeout_sec=timeout_sec)
    if success:
        logger.info("Telegram open alert sent for %s (%s)", signal.get("symbol"), signal.get("side"))
    return success


def send_telegram_close_alert(
    trade: dict[str, Any],
    stats: dict[str, Any],
    bot_token: str | None = None,
    chat_id: str | None = None,
    timeout_sec: float = 5.0,
) -> bool:
    """Dispatch trade closing message to Telegram."""
    text = format_trade_close_message(trade, stats)
    success = send_telegram_message(text, bot_token=bot_token, chat_id=chat_id, timeout_sec=timeout_sec)
    if success:
        logger.info("Telegram close alert sent for %s (%s, reason=%s)", trade.get("symbol"), trade.get("side"), trade.get("exit_reason"))
    return success


class LivePerformanceTracker:
    """Maintains persistent cumulative trade performance statistics and schema-v3 attributed history."""

    def __init__(self, filepath: Path | str | None = None) -> None:
        self.filepath = Path(filepath) if filepath else PERFORMANCE_TRACKER_PATH
        self.stats: dict[str, Any] = {
            "total_trades": 0,
            "tp_count": 0,
            "sl_count": 0,
            "breakeven_count": 0,
            "time_stop_count": 0,
            "cumulative_gross_r": 0.0,
            "cumulative_net_r": 0.0,
            "cumulative_net_pnl": 0.0,
            "win_rate": 0.0,
            "by_strategy": {},
            "history": [],
        }
        self.load()

    def load(self) -> None:
        if self.filepath.exists():
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.stats.update(data)
                    if "by_strategy" not in self.stats or not isinstance(self.stats["by_strategy"], dict):
                        self.stats["by_strategy"] = {}
            except Exception as exc:
                logger.warning("Failed to load performance tracker from %s: %s", self.filepath, exc)

    def save(self) -> None:
        try:
            self.filepath.parent.mkdir(parents=True, exist_ok=True)
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(self.stats, f, indent=2)
        except Exception as exc:
            logger.error("Failed to save performance tracker to %s: %s", self.filepath, exc)

    def record_closed_trade(self, trade: dict[str, Any]) -> dict[str, Any]:
        """Update cumulative and per-strategy counters with full Phase 1 attribution."""
        net_r = float(trade.get("net_r", 0.0))
        gross_r = float(trade.get("gross_r", net_r))
        net_pnl = float(trade.get("net_pnl", 0.0))
        reason = str(trade.get("exit_reason", "")).lower()

        outcome_bucket = "breakeven"
        if "tp2" in reason or "runner" in reason or net_r > 0.05:
            self.stats["tp_count"] += 1
            outcome_bucket = "tp"
        elif "breakeven" in reason or abs(gross_r) <= 0.05:
            self.stats["breakeven_count"] += 1
            outcome_bucket = "breakeven"
        elif ("stop" in reason and "time_stop" not in reason and "trailing" not in reason) or net_r < -0.05:
            self.stats["sl_count"] += 1
            outcome_bucket = "sl"
        else:
            self.stats["breakeven_count"] += 1
            outcome_bucket = "breakeven"

        if "time_stop" in reason:
            self.stats["time_stop_count"] += 1

        self.stats["total_trades"] = (
            self.stats["tp_count"] + self.stats["sl_count"] + self.stats["breakeven_count"]
        )
        self.stats["cumulative_gross_r"] = round(self.stats["cumulative_gross_r"] + gross_r, 4)
        self.stats["cumulative_net_r"] = round(self.stats["cumulative_net_r"] + net_r, 4)
        self.stats["cumulative_net_pnl"] = round(self.stats["cumulative_net_pnl"] + net_pnl, 2)

        tot = self.stats["total_trades"]
        self.stats["win_rate"] = round((self.stats["tp_count"] / tot * 100.0), 1) if tot > 0 else 0.0

        cfg_loaded = load_research_config()
        cfg_hash = trade.get("config_hash") or cfg_loaded.config_hash
        model_ver = trade.get("model_version") or str(cfg_loaded.data.get("model_version", "stigma-phase1-v1"))
        tf_val = trade.get("timeframe") or trade.get("tf")
        strat_mode = trade.get("strategy_mode")
        macro_mode = trade.get("macro_mode") or "Autonomous"
        source_val = trade.get("source") or "LOCAL"

        strat_id = trade.get("strategy_id")
        if not strat_id and trade.get("symbol") and tf_val and strat_mode:
            try:
                strat_id = build_strategy_identity(
                    symbol=str(trade["symbol"]),
                    timeframe=str(tf_val),
                    strategy_mode=str(strat_mode),
                    macro_mode=str(macro_mode),
                    source=str(source_val),
                    model_version=str(model_ver),
                    config_hash=str(cfg_hash),
                ).strategy_id
            except ValueError:
                strat_id = None

        if strat_id:
            by_s = self.stats.setdefault("by_strategy", {})
            s_rec = by_s.setdefault(
                strat_id,
                {
                    "total_trades": 0,
                    "tp_count": 0,
                    "sl_count": 0,
                    "breakeven_count": 0,
                    "cumulative_gross_r": 0.0,
                    "cumulative_net_r": 0.0,
                    "cumulative_net_pnl": 0.0,
                },
            )
            s_rec["total_trades"] += 1
            if outcome_bucket == "tp":
                s_rec["tp_count"] += 1
            elif outcome_bucket == "sl":
                s_rec["sl_count"] += 1
            else:
                s_rec["breakeven_count"] += 1
            s_rec["cumulative_gross_r"] = round(s_rec["cumulative_gross_r"] + gross_r, 4)
            s_rec["cumulative_net_r"] = round(s_rec["cumulative_net_r"] + net_r, 4)
            s_rec["cumulative_net_pnl"] = round(s_rec["cumulative_net_pnl"] + net_pnl, 2)

        exit_ts = trade.get("exit_time")
        hist_entry = {
            "schema_version": 3,
            "strategy_id": strat_id,
            "signal_id": trade.get("signal_id"),
            "source": source_val,
            "symbol": trade.get("symbol"),
            "timeframe": tf_val,
            "tf": tf_val,
            "strategy_mode": strat_mode,
            "macro_mode": macro_mode,
            "macro_source_type": trade.get("macro_source_type"),
            "macro_status": trade.get("macro_status"),
            "macro_timestamp": trade.get("macro_timestamp"),
            "model_version": model_ver,
            "config_hash": cfg_hash,
            "execution_model": trade.get("execution_model") or "OHLC_PAPER_SIMULATION",
            "side": trade.get("side"),
            "signal_time": trade.get("signal_time"),
            "entry_time": trade.get("entry_time"),
            "exit_time": exit_ts,
            "entry": trade.get("entry"),
            "exit": trade.get("exit"),
            "net_pnl": round(net_pnl, 2),
            "gross_r": round(gross_r, 4),
            "net_r": round(net_r, 4),
            "units": trade.get("units"),
            "cost_proxy_price": trade.get("cost_price"),
            "cost_basis": "CONFIGURED_SPREAD_COMMISSION_SLIPPAGE_PROXY",
            "actual_broker_fill": False,
            "actual_commission_usd": None,
            "actual_swap_usd": None,
            "exit_reason": trade.get("exit_reason"),
            "time": exit_ts if exit_ts is not None else str(time.strftime("%Y-%m-%d %H:%M:%S")),
        }
        self.stats["history"].append(hist_entry)

        self.save()
        return self.get_stats()

    def get_stats(self) -> dict[str, Any]:
        return dict(self.stats)

    def reset(self) -> None:
        self.stats = {
            "total_trades": 0,
            "tp_count": 0,
            "sl_count": 0,
            "breakeven_count": 0,
            "time_stop_count": 0,
            "cumulative_gross_r": 0.0,
            "cumulative_net_r": 0.0,
            "cumulative_net_pnl": 0.0,
            "win_rate": 0.0,
            "by_strategy": {},
            "history": [],
        }
        self.save()


ISO_CURRENCIES = {"EUR", "GBP", "USD", "JPY", "CHF", "CAD", "AUD", "NZD", "XAU", "XAG", "XPT"}


def extract_currency_exposures(symbol: str, side: str) -> list[tuple[str, int]]:
    """Return directional currency legs as (currency, sign) where +1 is long and -1 is short."""
    sym = str(symbol).upper().strip()
    sign = 1 if str(side).upper() == "LONG" else -1
    if len(sym) == 6 and sym[:3] in ISO_CURRENCIES and sym[3:] in ISO_CURRENCIES:
        return [(sym[:3], sign), (sym[3:], -sign)]
    if sym.endswith("USDT") and len(sym) > 4:
        return [(sym[:-4], sign), ("USDT", -sign)]
    return [(sym, sign)]


class LivePositionTracker:
    """Tracks active open positions, cursors, and SL cooldowns keyed by canonical 6-part `strategy_id`.

    Legacy Quarantine Mechanism (Phase 1 Defect A):
    Any non-canonical keys (e.g., pre-Phase-1 `SYMBOL:STRATEGY_MODE` keys that lack timeframe,
    macro_mode, source, and config_hash) found in `live_positions.json`, `.pending.json`,
    `.cursors.json`, or `.cooldowns.json` are non-destructively quarantined into
    `<filepath>.quarantine.json` so they cannot corrupt or block isolated strategies.
    """

    def __init__(
        self,
        filepath: Path | str | None = None,
        perf_tracker: LivePerformanceTracker | None = None,
    ) -> None:
        self.filepath = Path(filepath) if filepath else LIVE_POSITIONS_PATH
        self.pending_path = self.filepath.with_suffix(".pending.json")
        self.cooldown_path = self.filepath.with_suffix(".cooldowns.json")
        self.cursor_path = self.filepath.with_suffix(".cursors.json")
        self.quarantine_path = self.filepath.with_suffix(".quarantine.json")
        self.perf_tracker = perf_tracker or LivePerformanceTracker()
        self.active_positions: dict[str, dict[str, Any]] = {}
        self.cooldowns: dict[str, str] = {}
        self.cursors: dict[str, str] = {}
        self.quarantined_legacy: dict[str, dict[str, Any]] = {
            "active_positions": {},
            "pending_positions": {},
            "cooldowns": {},
            "cursors": {},
        }
        self.load()

    def _make_key(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode: str | None = None,
        *,
        timeframe: str | None = None,
        macro_mode: str = "Autonomous",
        source: str = "LOCAL",
        model_version: str | None = None,
        config_hash: str | None = None,
    ) -> str:
        return resolve_tracker_identity_key(
            symbol_or_identity,
            strategy_mode,
            timeframe=timeframe,
            macro_mode=macro_mode,
            source=source,
            model_version=model_version,
            config_hash=config_hash,
        )

    def _partition_canonical_vs_legacy(
        self,
        raw_map: dict[str, Any],
        bucket_name: str,
    ) -> dict[str, Any]:
        clean: dict[str, Any] = {}
        for k, v in raw_map.items():
            if is_canonical_strategy_id(k):
                clean[k] = v
            else:
                self.quarantined_legacy[bucket_name][k] = v
        return clean

    def _persist_quarantine_if_needed(self) -> None:
        has_any = any(bool(d) for d in self.quarantined_legacy.values())
        if not has_any:
            return
        try:
            existing: dict[str, Any] = {}
            if self.quarantine_path.exists():
                existing = json.loads(self.quarantine_path.read_text(encoding="utf-8"))
            payload = {
                "quarantined_at_utc": datetime.now(timezone.utc).isoformat(),
                "reason": "LEGACY_NON_UNIQUE_STRATEGY_KEYS_QUARANTINED_PHASE1",
                "active_positions": {
                    **(existing.get("active_positions") or {}),
                    **self.quarantined_legacy["active_positions"],
                },
                "pending_positions": {
                    **(existing.get("pending_positions") or {}),
                    **self.quarantined_legacy["pending_positions"],
                },
                "cooldowns": {
                    **(existing.get("cooldowns") or {}),
                    **self.quarantined_legacy["cooldowns"],
                },
                "cursors": {
                    **(existing.get("cursors") or {}),
                    **self.quarantined_legacy["cursors"],
                },
            }
            self.quarantine_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.quarantine_path.with_suffix(self.quarantine_path.suffix + ".tmp")
            tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp.replace(self.quarantine_path)
        except Exception as exc:
            logger.warning("Could not write legacy quarantine file %s: %s", self.quarantine_path, exc)

    def mark_evaluated(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode_or_time: Any = None,
        time_val: Any = None,
        **kwargs: Any,
    ) -> None:
        if time_val is None and (
            isinstance(symbol_or_identity, (StrategyIdentity, dict))
            or (isinstance(symbol_or_identity, str) and is_canonical_strategy_id(symbol_or_identity))
        ):
            key = self._make_key(symbol_or_identity)
            ts = str(strategy_mode_or_time)
        else:
            key = self._make_key(symbol_or_identity, str(strategy_mode_or_time), **kwargs)
            ts = str(time_val)
        self.cursors[key] = ts
        self.cursor_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cursor_path.with_suffix(self.cursor_path.suffix + ".tmp")
        tmp.write_text(json.dumps(self.cursors, indent=2), encoding="utf-8")
        tmp.replace(self.cursor_path)

    def last_evaluated(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode: str | None = None,
        **kwargs: Any,
    ) -> str | None:
        key = self._make_key(symbol_or_identity, strategy_mode, **kwargs)
        return self.cursors.get(key)

    def queue_position(self, signal: dict[str, Any], units: float = 1.0, cost_price: float = 0.0) -> dict[str, Any]:
        """Queue a close-bar intent under its unique canonical `strategy_id`."""
        key = self._make_key(signal)
        if key in self.active_positions:
            raise ValueError(f"Position already active or pending for strategy_id={key}")
        cfg_loaded = load_research_config()
        pos = {
            **signal,
            "key": key,
            "strategy_id": key,
            "config_hash": signal.get("config_hash") or cfg_loaded.config_hash,
            "model_version": signal.get("model_version") or cfg_loaded.data.get("model_version", "stigma-phase1-v1"),
            "execution_model": "OHLC_PAPER_SIMULATION",
            "status": "PENDING_NEXT_OPEN",
            "signal_time": str(signal["bar_time"]),
            "units": float(units),
            "cost_price": float(cost_price),
            "bars_held": 0,
        }
        self.active_positions[key] = pos
        self.save()
        return pos

    def load(self) -> None:
        quarantined_any = False
        if self.filepath.exists():
            try:
                raw_open = json.loads(self.filepath.read_text(encoding="utf-8"))
                if isinstance(raw_open, dict):
                    self.active_positions = self._partition_canonical_vs_legacy(raw_open, "active_positions")
                    if self.quarantined_legacy["active_positions"]:
                        quarantined_any = True
            except Exception as exc:
                logger.warning("Failed to load active positions from %s: %s", self.filepath, exc)

        if self.pending_path.exists():
            try:
                raw_pending = json.loads(self.pending_path.read_text(encoding="utf-8"))
                if isinstance(raw_pending, dict):
                    clean_pending = self._partition_canonical_vs_legacy(raw_pending, "pending_positions")
                    if self.quarantined_legacy["pending_positions"]:
                        quarantined_any = True
                    for key, pos in clean_pending.items():
                        self.active_positions.setdefault(key, pos)
            except Exception as exc:
                logger.warning("Failed to load pending positions from %s: %s", self.pending_path, exc)

        if self.cooldown_path.exists():
            try:
                raw_cd = json.loads(self.cooldown_path.read_text(encoding="utf-8"))
                if isinstance(raw_cd, dict):
                    self.cooldowns = self._partition_canonical_vs_legacy(raw_cd, "cooldowns")
                    if self.quarantined_legacy["cooldowns"]:
                        quarantined_any = True
            except Exception as exc:
                logger.warning("Failed to load SL cooldowns from %s: %s", self.cooldown_path, exc)

        if self.cursor_path.exists():
            try:
                raw_cur = json.loads(self.cursor_path.read_text(encoding="utf-8"))
                if isinstance(raw_cur, dict):
                    self.cursors = self._partition_canonical_vs_legacy(raw_cur, "cursors")
                    if self.quarantined_legacy["cursors"]:
                        quarantined_any = True
            except Exception as exc:
                logger.warning("Failed to load cursors from %s: %s", self.cursor_path, exc)

        if quarantined_any:
            self._persist_quarantine_if_needed()
            self.save()
            if self.cursor_path.exists():
                tmp = self.cursor_path.with_suffix(self.cursor_path.suffix + ".tmp")
                tmp.write_text(json.dumps(self.cursors, indent=2), encoding="utf-8")
                tmp.replace(self.cursor_path)

    def save(self) -> None:
        try:
            self.filepath.parent.mkdir(parents=True, exist_ok=True)
            opened = {k: p for k, p in self.active_positions.items() if p.get("status", "OPEN") == "OPEN"}
            pending = {k: p for k, p in self.active_positions.items() if p.get("status") == "PENDING_NEXT_OPEN"}
            for path, data in [
                (self.filepath, opened),
                (self.pending_path, pending),
                (self.cooldown_path, self.cooldowns),
            ]:
                temporary = path.with_suffix(path.suffix + ".tmp")
                temporary.write_text(json.dumps(data, indent=2), encoding="utf-8")
                temporary.replace(path)
        except Exception as exc:
            logger.error("Failed to save active positions to %s: %s", self.filepath, exc)

    def _parse_utc(self, ts: Any):
        dt = datetime.fromisoformat(str(ts))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

    def check_sl_cooldown(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode_or_bar_time: Any = None,
        bar_time: Any = None,
        cooldown_bars: int | None = None,
        **kwargs: Any,
    ) -> tuple[bool, str | None]:
        """Block re-entry for `cooldown_bars` strictly per canonical `strategy_id` after a full SL."""
        if bar_time is None and (
            isinstance(symbol_or_identity, (StrategyIdentity, dict))
            or (isinstance(symbol_or_identity, str) and is_canonical_strategy_id(symbol_or_identity))
        ):
            key = self._make_key(symbol_or_identity)
            eff_bar_time = strategy_mode_or_bar_time
        else:
            key = self._make_key(symbol_or_identity, str(strategy_mode_or_bar_time), **kwargs)
            eff_bar_time = bar_time

        bars = (
            int(load_research_config().data["risk"]["sl_cooldown_bars"])
            if cooldown_bars is None else int(cooldown_bars)
        )
        if bars <= 0:
            return True, None
        until_str = self.cooldowns.get(key)
        if not until_str:
            return True, None
        try:
            bar_dt = self._parse_utc(eff_bar_time)
            until_dt = self._parse_utc(until_str)
        except Exception:
            return True, None
        if bar_dt <= until_dt:
            return False, f"SL_COOLDOWN_ACTIVE(strategy_id={key},until={until_str})"
        del self.cooldowns[key]
        self.save()
        return True, None

    def check_currency_limit(
        self,
        symbol: str,
        side: str,
        max_per_currency: int | None = None,
    ) -> tuple[bool, str | None]:
        """Enforce directional same-currency exposure cap across open/pending unprotected trades."""
        limit = (
            int(load_research_config().data["risk"]["max_same_currency_exposure"])
            if max_per_currency is None else int(max_per_currency)
        )
        if limit <= 0:
            return True, None
        counts: dict[tuple[str, int], int] = {}
        for pos in self.active_positions.values():
            if pos.get("tp1_hit") or pos.get("breakeven_triggered"):
                continue
            p_sym = pos.get("symbol", "")
            p_side = pos.get("side", "")
            if not p_sym or not p_side:
                continue
            for leg in extract_currency_exposures(p_sym, p_side):
                counts[leg] = counts.get(leg, 0) + 1
        for cur, leg_sign in extract_currency_exposures(symbol, side):
            used = counts.get((cur, leg_sign), 0)
            if used >= limit:
                dir_label = "LONG" if leg_sign > 0 else "SHORT"
                return False, f"CURRENCY_EXPOSURE_LIMIT({cur}:{dir_label}={used}/{limit})"
        return True, None

    def _find_matching_legacy_call_key(self, symbol: str, strategy_mode: str, kwargs: dict[str, Any]) -> str:
        """Strict exact-identity resolution. No fuzzy matching: a 2-arg lookup can only match the
        identity it fully describes (default timeframe/macro/source unless given explicitly)."""
        return self._make_key(symbol, strategy_mode, **kwargs)

    def has_position(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode: str | None = None,
        **kwargs: Any,
    ) -> bool:
        if strategy_mode is not None and isinstance(symbol_or_identity, str) and not is_canonical_strategy_id(symbol_or_identity):
            key = self._find_matching_legacy_call_key(symbol_or_identity, strategy_mode, kwargs)
        else:
            key = self._make_key(symbol_or_identity, strategy_mode, **kwargs)
        return key in self.active_positions

    def get_position(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any] | None:
        if strategy_mode is not None and isinstance(symbol_or_identity, str) and not is_canonical_strategy_id(symbol_or_identity):
            key = self._find_matching_legacy_call_key(symbol_or_identity, strategy_mode, kwargs)
        else:
            key = self._make_key(symbol_or_identity, strategy_mode, **kwargs)
        return self.active_positions.get(key)

    def open_position(self, signal: dict[str, Any], units: float = 1.0, cost_price: float = 0.0) -> dict[str, Any]:
        """Register a new open simulated/paper position under its unique canonical `strategy_id`."""
        sym = signal["symbol"].upper()
        strat = signal.get("strategy_mode", "OU_ONLY").upper()
        key = self._make_key(signal)
        if key in self.active_positions:
            raise ValueError(f"Position already active for strategy_id={key}")

        cfg_loaded = load_research_config()
        entry = float(signal["entry"])
        sl = float(signal["stop_loss"])
        tp1 = float(signal["tp1"])
        tp2 = float(signal["tp2"])
        risk = float(signal.get("risk", abs(entry - sl)))
        max_bars = int(signal.get("max_hold_bars", signal.get("dynamic_time_stop", 24)))

        pos = {
            "key": key,
            "strategy_id": key,
            "source": signal.get("source", "LOCAL"),
            "symbol": sym,
            "timeframe": signal.get("timeframe", "M15"),
            "strategy_mode": strat,
            "macro_mode": signal.get("macro_mode", "Autonomous"),
            "config_hash": signal.get("config_hash") or cfg_loaded.config_hash,
            "model_version": signal.get("model_version") or cfg_loaded.data.get("model_version", "stigma-phase1-v1"),
            "execution_model": "OHLC_PAPER_SIMULATION",
            "side": signal["side"],
            "entry": entry,
            "stop_loss": sl,
            "initial_stop_loss": sl,
            "tp1": tp1,
            "tp2": tp2,
            "initial_risk": max(risk, 1e-8),
            "max_hold_bars": max_bars,
            "bars_held": 0,
            "tp1_hit": False,
            "tp1_exit_price": None,
            "tp2_hit": False,
            "tp2_exit_price": None,
            "tp_mode": signal.get("tp_mode", "scale_out"),
            "breakeven_triggered": False,
            "cost_price": cost_price,
            "units": units,
            "entry_time": signal.get("bar_time", str(time.strftime("%Y-%m-%d %H:%M:%S"))),
            "status": "OPEN",
        }
        self.active_positions[key] = pos
        self.save()
        logger.info("Opened paper position [%s]: %s @ %.5f (SL: %.5f, TP1: %.5f, TP2: %.5f)", key, pos["side"], entry, sl, tp1, tp2)
        return pos

    def update_candle(
        self,
        symbol_or_identity: str | StrategyIdentity | dict[str, Any],
        strategy_mode_or_candle: Any = None,
        candle: dict[str, Any] | None = None,
        kalman_level: float = 0.0,
        atr: float = 0.0,
        should_weekend_close: bool = False,
        **kwargs: Any,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        """Advance once per closed candle through the shared OHLC state machine."""
        from stigma.position_engine import fill_next_open, advance_position

        if candle is None and isinstance(strategy_mode_or_candle, dict) and (
            isinstance(symbol_or_identity, (StrategyIdentity, dict))
            or (isinstance(symbol_or_identity, str) and is_canonical_strategy_id(symbol_or_identity))
        ):
            key = self._make_key(symbol_or_identity)
            eff_candle = strategy_mode_or_candle
        else:
            if candle is None:
                raise ValueError("update_candle requires candle dictionary")
            if isinstance(symbol_or_identity, str) and not is_canonical_strategy_id(symbol_or_identity):
                key = self._find_matching_legacy_call_key(symbol_or_identity, str(strategy_mode_or_candle), kwargs)
            else:
                key = self._make_key(symbol_or_identity, str(strategy_mode_or_candle), **kwargs)
            eff_candle = candle

        pos = self.active_positions.get(key)
        if pos is None:
            return None, None
        when = str(eff_candle["time"])
        if pos.get("status") == "PENDING_NEXT_OPEN":
            if when <= pos["signal_time"]:
                return None, None
            pos = fill_next_open(pos, eff_candle, units=pos["units"], cost_price=pos["cost_price"])
            pos["key"] = key
            pos["strategy_id"] = key
            pos["execution_model"] = "OHLC_PAPER_SIMULATION"
            self.active_positions[key] = pos
        closed = advance_position(
            pos, eff_candle, kalman_level=kalman_level, atr=atr,
            should_weekend_close=should_weekend_close,
            config=load_research_config().data,
        )
        if closed is None:
            self.save()
            return None, None
        closed["strategy_id"] = key
        closed["execution_model"] = "OHLC_PAPER_SIMULATION"
        stats = self.perf_tracker.record_closed_trade(closed)
        if closed.get("exit_reason") in ("stop", "gap_stop"):
            cooldown_bars = int(load_research_config().data["risk"]["sl_cooldown_bars"])
            if cooldown_bars > 0:
                tf_code = str(closed.get("timeframe", "M15")).upper()
                if tf_code not in VALID_TIMEFRAMES:
                    raise ValueError(f"Invalid timeframe '{tf_code}' when computing SL cooldown")
                tf_min = VALID_TIMEFRAMES[tf_code]
                try:
                    until_dt = self._parse_utc(closed["exit_time"]) + timedelta(minutes=tf_min * cooldown_bars)
                    self.cooldowns[key] = until_dt.isoformat()
                except Exception as exc:
                    logger.warning("Could not set SL cooldown for %s: %s", key, exc)
        del self.active_positions[key]
        self.save()
        return closed, stats
