"""Deterministic OHLC accounting shared by backtest and paper tracking.

Known stop first; then TP1 half and TP2; new TP1 breakeven activates next bar.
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
            'tp1_exit_price':None,'tp1_exit_bar':None,'breakeven_triggered':False,
            'status':'OPEN','last_processed_time':None}

def finish_position(pos, price, reason, time):
    direction=1 if pos['side']=='LONG' else -1
    gross=(float(price)-pos['entry'])*direction
    if pos['tp1_hit']:
        gross=0.5*(pos['tp1_exit_price']-pos['entry'])*direction+0.5*gross
    net=gross-pos.get('cost_price',0.0); risk=pos['initial_risk']
    return {**pos,'exit':float(price),'exit_time':str(time),'exit_reason':reason,
            'gross_pnl_unit':float(gross),'net_pnl_unit':float(net),
            'net_pnl':float(net*pos.get('units',1.0)), 'gross_r':float(gross/risk),
            'net_r':float(net/risk),'return_r':float(net/risk)}

def advance_position(pos, candle, *, kalman_level=0.0, atr=0.0, should_weekend_close=False, tp_mode='scale_out'):
    time=str(candle['time'])
    if pos.get('last_processed_time')==time: return None
    if pos.get('last_processed_time') and time<pos['last_processed_time']:
        raise ValueError('Out-of-order position candle')
    pos['last_processed_time']=time
    pos['bars']=pos.get('bars',pos.get('bars_held',0))+1
    pos['bars_held']=pos['bars']
    o,h,l,c=(float(candle[k]) for k in ('open','high','low','close'))
    long=pos['side']=='LONG'; entry=pos['entry']; stop=pos['stop_loss']
    old_stop_hit=l<=stop if long else h>=stop
    momentum=pos.get('regime')=='KALMAN_MOMENTUM' or pos.get('strategy_mode') in ('MOM_ONLY','KALMAN_MOMENTUM')
    if momentum and not old_stop_hit:
        if not pos['tp1_hit']:
            if (h>=entry+0.9*pos['initial_risk'] if long else l<=entry-0.9*pos['initial_risk']):
                pos['breakeven_triggered']=True
                pos['stop_loss']=max(stop,entry) if long else min(stop,entry)
        elif atr>0:
            trail=kalman_level-1.2*atr if long else kalman_level+1.2*atr
            pos['stop_loss']=max(stop,trail) if long else min(stop,trail)
    stop=pos['stop_loss']; tp1=pos['tp1']; tp2=pos['tp2']
    if should_weekend_close: return finish_position(pos,o,'weekend_close',time)
    protected=pos['tp1_hit'] or pos.get('breakeven_triggered',False)
    if (o<=stop if long else o>=stop):
        return finish_position(pos,o,'breakeven_gap_stop' if protected else 'gap_stop',time)
    if (l<=stop if long else h>=stop):
        return finish_position(pos,stop,'breakeven_stop' if protected else 'stop',time)
    if tp_mode=='scale_out' and not pos['tp1_hit']:
        if (h>=tp1 if long else l<=tp1):
            pos['tp1_hit']=True
            pos['tp1_exit_price']=o if (o>=tp1 if long else o<=tp1) else tp1
            pos['tp1_exit_bar']=pos['bars']; pos['stop_loss']=entry
    if (o>=tp2 if long else o<=tp2): return finish_position(pos,o,'gap_tp2',time)
    if (h>=tp2 if long else l<=tp2): return finish_position(pos,tp2,'tp2',time)
    if pos['bars']>=pos['max_hold_bars']: return finish_position(pos,c,'time_stop',time)
    return None
