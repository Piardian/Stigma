"""Deterministic OHLC accounting shared by backtest and paper tracking.

Known stop first; then TP1 half and TP2; new TP1 breakeven activates next bar.
Momentum runner mode: TP1 (50% @ 1.0R) -> Breakeven, TP2 (25% @ Liquidity), Runner (25% trailed).
OHLC does not reveal tick order. This is a declared model, not broker fills.
"""
from __future__ import annotations

def fill_next_open(signal, candle, *, units=1.0, cost_price=0.0):
    entry=float(candle['open']); shift=entry-float(signal['entry'])
    stop=float(signal['stop_loss']+shift)
    return {**signal,'entry':entry,'stop_loss':stop,'initial_stop_loss':stop,
            'tp1':float(signal['tp1']+shift),'tp2':float(signal['tp2']+shift),
            'initial_risk':abs(entry-stop),'units':float(units),'cost_price':float(cost_price),
            'entry_time':str(candle['time']),'bars':0,'bars_held':0,'tp1_hit':False,
            'tp1_exit_price':None,'tp1_exit_bar':None,'tp2_hit':False,
            'tp2_exit_price':None,'tp2_exit_bar':None,'breakeven_triggered':False,
            'status':'OPEN','last_processed_time':None}

def finish_position(pos, price, reason, time):
    direction=1 if pos['side']=='LONG' else -1
    exit_p = float(price)
    risk = pos['initial_risk']
    if pos.get('tp2_hit'):
        # 3-Stage: 50% at TP1, 25% at TP2, 25% at final exit (runner)
        gross = (
            0.50 * (pos['tp1_exit_price'] - pos['entry']) * direction
            + 0.25 * (pos['tp2_exit_price'] - pos['entry']) * direction
            + 0.25 * (exit_p - pos['entry']) * direction
        )
    elif pos.get('tp1_hit'):
        # 2-Stage: 50% at TP1, 50% at final exit
        gross = (
            0.50 * (pos['tp1_exit_price'] - pos['entry']) * direction
            + 0.50 * (exit_p - pos['entry']) * direction
        )
    else:
        # Full exit
        gross = (exit_p - pos['entry']) * direction

    net = gross - pos.get('cost_price', 0.0)
    return {**pos, 'exit': exit_p, 'exit_time': str(time), 'exit_reason': reason,
            'gross_pnl_unit': float(gross), 'net_pnl_unit': float(net),
            'net_pnl': float(net * pos.get('units', 1.0)), 'gross_r': float(gross / risk),
            'net_r': float(net / risk), 'return_r': float(net / risk)}

def advance_position(pos, candle, *, kalman_level=0.0, atr=0.0, should_weekend_close=False, tp_mode='scale_out', config=None):
    if config is None:
        from stigma.config import load_research_config
        config = load_research_config().data
    trail_mult = float(config['momentum']['trail_atr_multiple'])
    ext_r = float(config['risk']['extend_hold_floating_r'])
    ext_mult = float(config['risk']['extend_hold_multiplier'])
    time=str(candle['time'])
    if pos.get('last_processed_time')==time: return None
    if pos.get('last_processed_time') and time<pos['last_processed_time']:
        raise ValueError('Out-of-order position candle')
    pos['last_processed_time']=time
    pos['bars']=pos.get('bars',pos.get('bars_held',0))+1
    pos['bars_held']=pos['bars']
    o,h,l,c=(float(candle[k]) for k in ('open','high','low','close'))
    long=pos['side']=='LONG'; entry=pos['entry']; stop=pos['stop_loss']
    momentum=pos.get('regime')=='KALMAN_MOMENTUM' or pos.get('strategy_mode') in ('MOM_ONLY','KALMAN_MOMENTUM')
    mode = pos.get('tp_mode', tp_mode)
    is_runner_mode = (mode == 'scale_out_runner')

    tp1=pos['tp1']; tp2=pos['tp2']
    protected=pos['tp1_hit'] or pos.get('breakeven_triggered',False)
    if should_weekend_close and not protected:
        return finish_position(pos,o,'weekend_close',time)
    if (o<=stop if long else o>=stop):
        return finish_position(pos,o,'breakeven_gap_stop' if protected else 'gap_stop',time)
    if (l<=stop if long else h>=stop):
        reason = 'runner_trail_stop' if pos.get('tp2_hit') else ('breakeven_stop' if protected else 'stop')
        return finish_position(pos,stop,reason,time)

    # TP1 check (50% scale out -> move stop to Breakeven)
    if not pos['tp1_hit']:
        if (h>=tp1 if long else l<=tp1):
            pos['tp1_hit']=True
            pos['tp1_exit_price']=o if (o>=tp1 if long else o<=tp1) else tp1
            pos['tp1_exit_bar']=pos['bars']
            pos['stop_loss']=entry
            pos['breakeven_triggered']=True

    # TP2 check
    if is_runner_mode:
        if pos['tp1_hit'] and not pos.get('tp2_hit'):
            if (h>=tp2 if long else l<=tp2):
                pos['tp2_hit']=True
                pos['tp2_exit_price']=o if (o>=tp2 if long else o<=tp2) else tp2
                pos['tp2_exit_bar']=pos['bars']
                # Lock in initial profit for the runner (at least entry + 0.5 risk)
                if long:
                    pos['stop_loss']=max(pos['stop_loss'], entry+0.5*pos['initial_risk'])
                else:
                    pos['stop_loss']=min(pos['stop_loss'], entry-0.5*pos['initial_risk'])
    else:
        # Classical 2-stage full close at TP2
        if (o>=tp2 if long else o<=tp2): return finish_position(pos,o,'gap_tp2',time)
        if (h>=tp2 if long else l<=tp2): return finish_position(pos,tp2,'tp2',time)

    # Causal Kalman runner ratchet: bar t's close-derived kalman_level tightens stop_loss for bar t+1 onward.
    if momentum and pos['tp1_hit'] and atr > 0:
        trail = kalman_level - trail_mult * atr if long else kalman_level + trail_mult * atr
        pos['stop_loss'] = max(pos['stop_loss'], trail) if long else min(pos['stop_loss'], trail)

    # Time stop check: extend hold room (2x max_hold_bars) when TP1/TP2 is hit
    # or floating profit is at least +0.50 R so near-target winners can finish.
    base_max_bars = int(pos.get('max_hold_bars', 24))
    direction = 1 if long else -1
    risk = max(float(pos.get('initial_risk', 1.0)), 1e-12)
    floating_r = ((c - entry) * direction) / risk
    extend_hold = bool(pos.get('tp2_hit') or pos.get('tp1_hit') or floating_r >= ext_r)
    max_bars = base_max_bars * ext_mult if extend_hold else base_max_bars
    if pos['bars']>=max_bars:
        return finish_position(pos,c,'runner_time_stop' if pos.get('tp2_hit') else 'time_stop',time)
    return None
