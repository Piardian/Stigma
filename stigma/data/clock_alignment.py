"""Explicit correction for the empirically audited non-UTC broker feed.

The normal API contract is UTC. FivePercentOnline-Real reported epochs were
10800 seconds ahead on Oct22/23, confirmed independently over the month by BTC
returns. A fresh heartbeat must confirm this mapping on EVERY retrieval.
Unexpected clock/DST changes fail closed instead of silently changing offsets.
"""
import pandas as pd

AUDITED_OFFSETS = {
    'FivePercentOnline-Real': (7200, 10800),  # EET (UTC+2) in winter / EEST (UTC+3) in summer
    'MetaQuotes-Demo': (7200, 10800),  # Observed on EURUSD, US30, and DE40; validate each fetch below.
}
HEARTBEAT_SYMBOLS = {
    'FivePercentOnline-Real': ('BTCUSD',),
    'MetaQuotes-Demo': ('EURUSD', 'US30', 'DE40'),
}
# Historical weekly-close fit over 417 MetaQuotes-Demo EURUSD samples matched
# the European EET/EEST calendar in 414 weeks. The few anomalous close weeks
# are reported separately; use this schedule for bar epochs across DST.
HISTORICAL_SERVER_ZONES = {
    'MetaQuotes-Demo': 'Europe/Athens',
}


def observed_offset_seconds(mt5, *, now=None):
    account = mt5.account_info() if hasattr(mt5, 'account_info') else None
    server = getattr(account, 'server', '')
    allowed = AUDITED_OFFSETS.get(server)
    if not allowed:
        return 0
    candidates = (allowed,) if isinstance(allowed, (int, float)) else tuple(allowed)

    # Confirm the server offset on each retrieval. A broker timestamp that is
    # 2-3 hours ahead of UTC is a local-server epoch, not a future market event.
    # Try several liquid symbols so one absent/stale CFD does not hide a valid
    # heartbeat; never guess when none matches an audited offset.
    clock = pd.Timestamp(now) if now is not None else pd.Timestamp.now(tz='UTC')
    if clock.tzinfo is None:
        raise ValueError('UTC-aware clock required')
    heartbeat_symbols = HEARTBEAT_SYMBOLS.get(server, ('BTCUSD',))
    for symbol in heartbeat_symbols:
        tick = mt5.symbol_info_tick(symbol)
        if tick is None:
            continue
        for offset in candidates:
            if abs(float(tick.time) - clock.timestamp() - offset) <= 60:
                return int(offset)

    raise ValueError('Audited broker clock not confirmed by a fresh heartbeat; data blocked')


def normalize_reported_frame(frame, offset_seconds, *, server=''):
    if frame.attrs.get('broker_clock_normalized'):
        raise ValueError('Broker timestamps already normalized')
    out=frame.copy()
    ix=pd.DatetimeIndex(out.index)
    if ix.tz is None:
        raise ValueError('Raw reported epochs must be explicitly UTC-labelled')

    zone = HISTORICAL_SERVER_ZONES.get(server)
    if zone:
        # MT5 epochs encode server wall time as Unix values. Infer each bar's
        # UTC+2/+3 offset from its candidate UTC instant, rather than applying
        # today's offset to months of history and shifting summer bars by 1h.
        corrected = ix - pd.Timedelta(seconds=int(offset_seconds))
        row_offsets = None
        for _ in range(3):
            local = corrected.tz_convert(zone)
            row_offsets = pd.to_timedelta(
                [int(ts.utcoffset().total_seconds()) for ts in local], unit='s'
            )
            next_corrected = ix - row_offsets
            if next_corrected.equals(corrected):
                break
            corrected = next_corrected
        current_zone_offset = int(pd.Timestamp.now(tz='UTC').tz_convert(zone).utcoffset().total_seconds())
        if current_zone_offset != int(offset_seconds):
            raise ValueError('Historical server-time schedule disagrees with fresh heartbeat; data blocked')
        # Keep the corrected instant but expose it as UTC. Strategy session
        # checks inspect Timestamp.hour directly and are defined in UTC.
        out.index = corrected.tz_convert('UTC')
        out.attrs.update(
            broker_clock_normalized=True,
            reported_epoch_offset_seconds=int(offset_seconds),
            historical_server_zone=zone,
            historical_offsets_seconds=sorted({int(x.total_seconds()) for x in row_offsets}),
            broker_server=server,
        )
    else:
        out.index=ix-pd.Timedelta(seconds=offset_seconds)
        out.attrs.update(broker_clock_normalized=True,reported_epoch_offset_seconds=offset_seconds,broker_server=server)
    return out
