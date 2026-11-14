import json
import pandas as pd

with open(r"C:\Users\piard\Desktop\StigmaProject\reports\performance_tracker.json", encoding="utf-8") as f:
    data = json.load(f)

history = data.get("history", [])
df = pd.DataFrame(history)
df["time"] = pd.to_datetime(df["time"])

print("=== OVERALL SUMMARY ===")
print("Total Trades:", len(df))
print("Total Net PnL ($):", round(df["net_pnl"].sum(), 2))
print("Total Net R:", round(df["net_r"].sum(), 4))
print("Total Gross R:", round(df["gross_r"].sum(), 4))

win_r = df[df["net_r"] > 0]
loss_r = df[df["net_r"] < 0]
zero_r = df[df["net_r"] == 0]
print(f"Positive R trades (> 0): {len(win_r)} ({len(win_r)/len(df)*100:.1f}%)")
print(f"Negative R trades (< 0): {len(loss_r)} ({len(loss_r)/len(df)*100:.1f}%)")
print(f"Scratch R trades (== 0): {len(zero_r)} ({len(zero_r)/len(df)*100:.1f}%)")

gross_win = df[df["net_pnl"] > 0]["net_pnl"].sum()
gross_loss = abs(df[df["net_pnl"] < 0]["net_pnl"].sum())
pf = (gross_win / gross_loss) if gross_loss > 0 else 999.0
print(f"Gross Wins ($): +{gross_win:.2f}")
print(f"Gross Losses ($): -{gross_loss:.2f}")
print(f"Profit Factor ($): {pf:.2f}")

gross_win_r = df[df["net_r"] > 0]["net_r"].sum()
gross_loss_r = abs(df[df["net_r"] < 0]["net_r"].sum())
pf_r = (gross_win_r / gross_loss_r) if gross_loss_r > 0 else 999.0
print(f"Gross Win R: +{gross_win_r:.2f} R")
print(f"Gross Loss R: -{gross_loss_r:.2f} R")
print(f"Profit Factor (R): {pf_r:.2f}")

print("\n=== EXIT REASONS ===")
print(df["exit_reason"].value_counts())

print("\n=== EXIT REASON PROFITABILITY ===")
for reason, group in df.groupby("exit_reason"):
    net_p = group["net_pnl"].sum()
    net_r_val = group["net_r"].sum()
    n_win = len(group[group["net_r"] > 0])
    n_loss = len(group[group["net_r"] < 0])
    print(f"{reason:20s}: count={len(group):2d} | Net PnL={net_p:9.2f}$ | Net R={net_r_val:6.2f}R | Win={n_win:2d} | Loss={n_loss:2d}")

print("\n=== BY ASSET CLASS ===")
crypto_syms = {"BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "SUIUSDT"}
metals_syms = {"XAUUSD", "XAGUSD", "XPTUSD"}
indices_syms = {"NAS100", "SP500", "US30", "DAX40", "UK100"}

def categorize(sym):
    if sym in crypto_syms: return "Crypto (Binance)"
    if sym in metals_syms: return "Commodity/Metal (MT5)"
    if sym in indices_syms: return "Stock Index (MT5)"
    return "Forex (MT5)"

df["category"] = df["symbol"].apply(categorize)
for cat, group in df.groupby("category"):
    net_p = group["net_pnl"].sum()
    net_r_val = group["net_r"].sum()
    n_win = len(group[group["net_r"] > 0])
    n_loss = len(group[group["net_r"] < 0])
    print(f"{cat:22s}: count={len(group):2d} | Net PnL={net_p:9.2f}$ | Net R={net_r_val:6.2f}R | Win={n_win:2d} | Loss={n_loss:2d}")

print("\n=== BY INDIVIDUAL SYMBOL ===")
for sym, group in df.groupby("symbol"):
    net_p = group["net_pnl"].sum()
    net_r_val = group["net_r"].sum()
    n_win = len(group[group["net_r"] > 0])
    n_loss = len(group[group["net_r"] < 0])
    print(f"{sym:10s}: count={len(group):2d} | Net PnL={net_p:9.2f}$ | Net R={net_r_val:6.2f}R | Win={n_win:2d} | Loss={n_loss:2d}")

print("\n=== TIMELINE (PHASE 1 vs PHASE 2) ===")
# Phase 1: before Nov 10 expansion (Oct 20 to Nov 10 16:30)
# Phase 2: after Nov 10 expansion (Nov 10 16:30 to Nov 14)
cutoff = pd.to_datetime("2026-11-10 16:30:00+00:00")
p1 = df[df["time"] <= cutoff]
p2 = df[df["time"] > cutoff]

print(f"Phase 1 (6 Whitelist Strategies, Oct 20 - Nov 10):")
print(f"  Trades: {len(p1)} | Net PnL: +{p1['net_pnl'].sum():.2f}$ | Net R: +{p1['net_r'].sum():.2f}R | Win: {len(p1[p1['net_r']>0])} | Loss: {len(p1[p1['net_r']<0])}")
print(f"Phase 2 (Full Universe 33 Assets, Nov 10 - Nov 14):")
print(f"  Trades: {len(p2)} | Net PnL: +{p2['net_pnl'].sum():.2f}$ | Net R: +{p2['net_r'].sum():.2f}R | Win: {len(p2[p2['net_r']>0])} | Loss: {len(p2[p2['net_r']<0])}")
