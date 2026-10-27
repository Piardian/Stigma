"""One bounded closed-bar calculation for offline and paper decisions.

350 is the existing scanner's requested history, 150 its minimum history.
Never pass a full-series Kalman/EMA state into this interface.
"""
from __future__ import annotations
import hashlib
import numpy as np
import pandas as pd
from stigma.quant_engine import calculate_hurst_vr, estimate_ou_half_life, evaluate_stigma_trigger

WINDOW_BARS = 350
MIN_BARS = 150

def prepare_decision_window(history, *, adaptive_kalman=True):
    from stigma.backtest_engine import prepare_features
    if not history.index.is_monotonic_increasing or history.index.has_duplicates:
        raise ValueError('Decision history must be unique and increasing')
    return prepare_features(history.iloc[-WINDOW_BARS:], adaptive_kalman=adaptive_kalman)

def evaluate_feature_window(f, *, cost_price=0.0, strategy_mode='OU_ONLY', macro_bias=0, session_type='binance', timeframe_minutes=60):
    """Evaluate only the final closed bar. Entry is at its next bar open.

    Session eligibility uses that next open's timestamp, available causally.
    Fingerprint includes every numerical trigger input, not just the side.
    """
    from stigma.backtest_engine import check_session_rules
    cols=['open','high','low','close','atr14','kalman_level','kalman_velocity','innovation_std','z_k','sigma_yz','sigma_yz_median50','ema_200']
    arrays={c:f[c].to_numpy(dtype=float) for c in cols}
    digest=hashlib.sha256()
    for c in cols: digest.update(np.asarray(arrays[c],dtype='<f8').tobytes())
    result={'signal':None,'reason':'INSUFFICIENT_DATA','input_sha256':digest.hexdigest(), 'regime':{'label':'INSUFFICIENT_DATA','hurst':float('nan'),'variance_ratio':float('nan')},'half_life':float('nan'), 'kalman_level':float(arrays['kalman_level'][-1]), 'atr':float(arrays['atr14'][-1]), 'z_score':float(arrays['z_k'][-1])}
    if len(f)<MIN_BARS: return result
    c=arrays['close']; levels=arrays['kalman_level']
    reg=calculate_hurst_vr(np.log(c[-100:]),window=100)
    result['regime']={'label':reg.label,'hurst':reg.hurst,'variance_ratio':reg.variance_ratio}
    ou=estimate_ou_half_life(c[-120:]-levels[-120:])
    result['ou']=ou
    result['half_life']=ou['half_life'] if ou['valid'] else float('nan')
    next_time=f.index[-1]+pd.Timedelta(minutes=timeframe_minutes)
    can_enter,_=check_session_rules(next_time,session_type)
    if not can_enter: result['reason']='SESSION_CLOSED'; return result
    if reg.label=='RANDOM_WALK_VETO': result['reason']='RANDOM_WALK_VETO'; return result
    mode=strategy_mode.upper()
    if (mode=='OU_ONLY' and reg.label!='OU_MEAN_REVERSION') or (mode=='MOM_ONLY' and reg.label!='KALMAN_MOMENTUM'):
        result['reason']='STRATEGY_MODE_VETO'; return result
    if reg.label=='OU_MEAN_REVERSION' and not ou['valid']:
        result['reason']='OU_HALFLIFE_OUT_OF_BOUNDS'; return result
    if reg.label not in ('OU_MEAN_REVERSION','KALMAN_MOMENTUM'):
        result['reason']='NO_EDGE'; return result
    eff_macro=(1 if c[-1]>arrays['ema_200'][-1] else -1) if str(macro_bias).lower()=='dynamic' or macro_bias==999 else int(macro_bias)
    sig,reason=evaluate_stigma_trigger(regime=reg.label,hurst=reg.hurst,variance_ratio=reg.variance_ratio,half_life=result['half_life'],z_score=arrays['z_k'],level=levels,velocity=arrays['kalman_velocity'],innovation_std=arrays['innovation_std'],atr=arrays['atr14'],open_=arrays['open'],close=c,high_=arrays['high'],low_=arrays['low'],ema_200=arrays['ema_200'],macro_bias=eff_macro,cost_price=cost_price,sigma_yz=arrays['sigma_yz'][-1],sigma_yz_median=arrays['sigma_yz_median50'][-1],strategy_mode=strategy_mode,return_reason=True)
    result.update(signal=sig,reason=reason)
    return result

def evaluate_closed_bar(history, *, adaptive_kalman=True, return_window=False, **kwargs):
    f=prepare_decision_window(history,adaptive_kalman=adaptive_kalman)
    decision=evaluate_feature_window(f,**kwargs)
    return (decision,f) if return_window else decision
