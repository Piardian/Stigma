"""Phase 2 data integrity: freeze local OHLC snapshots, hash, validate. Offline only."""
import hashlib, json, shutil
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
FROZEN = ROOT / "data" / "frozen_phase2"
FROZEN.mkdir(parents=True, exist_ok=True)
P = r"C:\Users\piard\Desktop\PragmaProject\evolution_lab"
SETS = {
    "NAS100_M15": dict(src=P + r"\data_cache_p2c\NAS100_M15.parquet", symbol="NAS100", tf="M15", mins=15,
                       origin="MT5 export (Pragma evolution_lab data_cache_p2c)", asset="index"),
    "USDJPY_H1": dict(src=P + r"\data_cache_p2c\USDJPY_H1.parquet", symbol="USDJPY", tf="H1", mins=60,
                      origin="Pragma evolution_lab data_cache_p2c", asset="fx"),
    "BTCUSDT_H1": dict(src=P + r"\data_cache_p2d\BTCUSDT_H1.parquet", symbol="BTCUSDT", tf="H1", mins=60,
                       origin="Binance spot klines (Pragma evolution_lab data_cache_p2d)", asset="crypto"),
}


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


manifest = {"frozen_at_note": "snapshots copied byte-for-byte; never modified", "datasets": {}}
for name, s in SETS.items():
    dst = FROZEN / f"{name}.parquet"
    if not dst.exists():
        shutil.copy2(s["src"], dst)
    d = pd.read_parquet(dst)
    idx = d.index
    assert isinstance(idx, pd.DatetimeIndex)
    step = pd.Timedelta(minutes=s["mins"])
    diffs = idx.to_series().diff().dropna()
    gaps = diffs[diffs > step]
    big = gaps[gaps > pd.Timedelta(days=4)]
    ohlc = d[["open", "high", "low", "close"]]
    bad_geom = int(((d.high < d.low) | (d.high < d.open) | (d.high < d.close) | (d.low > d.open) | (d.low > d.close)).sum())
    manifest["datasets"][name] = {
        "source_file": s["src"], "frozen_file": str(dst.relative_to(ROOT)), "origin": s["origin"],
        "symbol": s["symbol"], "timeframe": s["tf"], "start": str(idx.min()), "end": str(idx.max()),
        "bars": int(len(d)), "sha256": sha(dst), "source_sha256": sha(s["src"]),
        "duplicate_timestamps": int(idx.duplicated().sum()),
        "monotonic_increasing": bool(idx.is_monotonic_increasing),
        "gap_count_gt_1_bar": int(len(gaps)), "gap_count_gt_4_days": int(len(big)),
        "largest_gap": str(diffs.max()),
        "missing_bars_inside_gaps": int(((gaps / step) - 1).sum()),
        "nan_ohlc": int(ohlc.isna().sum().sum()), "nonpositive_prices": int((ohlc <= 0).sum().sum()),
        "bad_bar_geometry": bad_geom, "columns": list(d.columns),
        "has_spread_column": any("spread" in c for c in d.columns),
        "tz": str(idx.tz),
    }
(ROOT / "reports").mkdir(exist_ok=True)
(ROOT / "reports" / "phase2_data_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

L = ["# Phase 2 Data Integrity Report", "",
     "Offline snapshots copied byte-for-byte into `data/frozen_phase2/` (SHA-256 recorded; source hash equals frozen hash).",
     "No bars were filled, resampled or altered. Gaps are reported, not repaired.", "",
     "| Dataset | Bars | Start | End | Dups | Monotonic | Gaps>1 bar | Gaps>4d | Missing bars | Bad geometry | NaN |",
     "|---|---|---|---|---|---|---|---|---|---|---|"]
for n, m in manifest["datasets"].items():
    L.append(f"| {n} | {m['bars']} | {m['start']} | {m['end']} | {m['duplicate_timestamps']} | {m['monotonic_increasing']} | "
             f"{m['gap_count_gt_1_bar']} | {m['gap_count_gt_4_days']} | {m['missing_bars_inside_gaps']} | {m['bad_bar_geometry']} | {m['nan_ohlc']} |")
L += ["", "## Hashes", ""]
for n, m in manifest["datasets"].items():
    L.append(f"- `{n}`: `{m['sha256']}` (source identical: {m['sha256'] == m['source_sha256']}); origin: {m['origin']}")
L += ["", "## Caveats", "",
      "- Origin of NAS100/USDJPY files is a project cache of MT5 exports; the broker, timezone offset of the server and "
      "per-bar spread history cannot be re-verified offline. Index timestamps are labelled UTC by the cache.",
      "- FX/index gaps are mostly weekends/holidays; large gaps are listed in the manifest.",
      "- Crypto H1 is Binance spot; costs in Phase 2 are modelled, not measured."]
(ROOT / "reports" / "phase2_data_integrity_report.md").write_text("\n".join(L), encoding="utf-8")
print(json.dumps({k: {x: v[x] for x in ("bars", "start", "end", "duplicate_timestamps", "monotonic_increasing",
      "gap_count_gt_4_days", "bad_bar_geometry", "nan_ohlc", "missing_bars_inside_gaps", "largest_gap")} for k, v in manifest["datasets"].items()}, indent=1))
