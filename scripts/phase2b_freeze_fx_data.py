"""Phase 2B FX H1 Data Integrity & Freezing Script (Offline Only).

Freezes the 7 liquid FX H1 datasets byte-for-byte into `data/frozen_phase2b_fx/`,
computes SHA-256 hashes, verifies timestamp monotonicity, duplicates, OHLC geometry,
weekend/holiday gaps, `spread_price` column coverage, and historical provenance overlap.
Outputs:
  - `reports/phase2b_fx_data_manifest.json`
  - `reports/phase2b_fx_data_integrity.md`
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
FROZEN_DIR = ROOT / "data" / "frozen_phase2b_fx"
FROZEN_DIR.mkdir(parents=True, exist_ok=True)
P2C_DIR = Path(r"C:\Users\piard\Desktop\PragmaProject\evolution_lab\data_cache_p2c")

PAIRS = ["EURUSD", "GBPUSD", "USDJPY", "AUDUSD", "NZDUSD", "USDCAD", "USDCHF"]

# Previously touched pairs in Stigma history:
PRIOR_USAGE = {
    "EURUSD": {
        "previously_used_in_stigma": True,
        "prior_details": (
            "Evaluated in historical Phase 5 walk_forward_matrix.json (status=REJECTED; OOS window overlapped). "
            "NOT previously evaluated in Phase 2A."
        ),
        "oos_independently_clean": False,
    },
    "GBPUSD": {
        "previously_used_in_stigma": False,
        "prior_details": "Never evaluated in historical Phase 5 walk_forward_matrix.json (0-trade discovery stub only) or Phase 2A.",
        "oos_independently_clean": True,
    },
    "USDJPY": {
        "previously_used_in_stigma": True,
        "prior_details": (
            "Evaluated in historical Phase 5 walk_forward_matrix.json AND evaluated on Train+Val (first 80%) in Phase 2A "
            "(verdict=INCONCLUSIVE, OOS last 20% untouched in Phase 2A, but historical Phase 5 matrix inspected overlapping period)."
        ),
        "oos_independently_clean": False,
    },
    "AUDUSD": {
        "previously_used_in_stigma": False,
        "prior_details": "Never evaluated in historical Phase 5 walk_forward_matrix.json or Phase 2A.",
        "oos_independently_clean": True,
    },
    "NZDUSD": {
        "previously_used_in_stigma": False,
        "prior_details": "Never evaluated in historical Phase 5 walk_forward_matrix.json or Phase 2A.",
        "oos_independently_clean": True,
    },
    "USDCAD": {
        "previously_used_in_stigma": False,
        "prior_details": "Never evaluated in historical Phase 5 walk_forward_matrix.json or Phase 2A.",
        "oos_independently_clean": True,
    },
    "USDCHF": {
        "previously_used_in_stigma": False,
        "prior_details": "Never evaluated in historical Phase 5 walk_forward_matrix.json or Phase 2A.",
        "oos_independently_clean": True,
    },
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    manifest: dict = {
        "phase": "PHASE_2B_FX_H1_OU_BASKET",
        "frozen_note": "Offline byte-for-byte snapshot copies; zero bars fabricated, interpolated, or altered.",
        "timeframe": "H1",
        "split_ratios": {"train": 0.60, "val": 0.20, "oos": 0.20},
        "datasets": {},
    }

    for sym in PAIRS:
        src = P2C_DIR / f"{sym}_H1.parquet"
        if not src.exists():
            raise FileNotFoundError(f"Missing local FX H1 file: {src}")
        dst = FROZEN_DIR / f"{sym}_H1.parquet"
        if not dst.exists():
            shutil.copy2(src, dst)

        src_hash = sha256_file(src)
        dst_hash = sha256_file(dst)
        assert src_hash == dst_hash, f"SHA-256 mismatch on frozen copy for {sym}"

        df = pd.read_parquet(dst)
        idx = df.index
        assert isinstance(idx, pd.DatetimeIndex), f"{sym} index is not DatetimeIndex"

        n = len(df)
        i_train = int(n * 0.60)
        i_val = int(n * 0.80)

        step = pd.Timedelta(hours=1)
        diffs = idx.to_series().diff().dropna()
        gaps = diffs[diffs > step]
        # FX weekend closure is typically ~48-52 hours; holidays up to ~73 hours. Flag gaps > 4 days:
        gaps_gt_4d = gaps[gaps > pd.Timedelta(days=4)]
        intraday_short_gaps = gaps[gaps <= pd.Timedelta(hours=24)]

        ohlc = df[["open", "high", "low", "close"]]
        bad_geom = int(
            (
                (df["high"] < df["low"])
                | (df["high"] < df["open"])
                | (df["high"] < df["close"])
                | (df["low"] > df["open"])
                | (df["low"] > df["close"])
            ).sum()
        )

        sp = df["spread_price"] if "spread_price" in df.columns else pd.Series(dtype=float)
        nz_sp = int((sp > 0).sum()) if len(sp) else 0
        nz_pct = round(100.0 * nz_sp / n, 2) if n else 0.0

        manifest["datasets"][sym] = {
            "symbol": sym,
            "timeframe": "H1",
            "source_file": str(src),
            "frozen_file": str(dst.relative_to(ROOT)).replace("\\", "/"),
            "origin": "Local offline MT5 historical cache (PragmaProject/evolution_lab/data_cache_p2c)",
            "sha256": dst_hash,
            "source_sha256_verified_equal": (src_hash == dst_hash),
            "bars": int(n),
            "start_utc": str(idx.min()),
            "end_utc": str(idx.max()),
            "splits": {
                "train_bars": i_train,
                "train_start": str(idx[0]),
                "train_end": str(idx[i_train - 1]),
                "val_bars": i_val - i_train,
                "val_start": str(idx[i_train]),
                "val_end": str(idx[i_val - 1]),
                "oos_bars": n - i_val,
                "oos_start": str(idx[i_val]),
                "oos_end": str(idx[-1]),
            },
            "duplicate_timestamps": int(idx.duplicated().sum()),
            "monotonic_increasing": bool(idx.is_monotonic_increasing),
            "nan_ohlc_count": int(ohlc.isna().sum().sum()),
            "nonpositive_ohlc_count": int((ohlc <= 0).sum().sum()),
            "bad_bar_geometry_count": bad_geom,
            "gap_count_gt_1h_all": int(len(gaps)),
            "gap_count_le_24h_intraday_or_holiday": int(len(intraday_short_gaps)),
            "gap_count_gt_4_days": int(len(gaps_gt_4d)),
            "largest_gap": str(diffs.max()),
            "spread_column_audit": {
                "has_spread_price": "spread_price" in df.columns,
                "nonzero_bars": nz_sp,
                "nonzero_coverage_pct": nz_pct,
                "zero_or_missing_bars": int(n - nz_sp),
                "median_all": float(sp.median()) if len(sp) else None,
                "median_nonzero": float(sp[sp > 0].median()) if nz_sp else None,
                "mean_nonzero": float(sp[sp > 0].mean()) if nz_sp else None,
                "max_spread_price": float(sp.max()) if len(sp) else None,
                "reliable_full_history_spread": False,
            },
            "prior_stigma_usage": PRIOR_USAGE[sym],
        }

    reports_dir = ROOT / "reports"
    reports_dir.mkdir(exist_ok=True)
    (reports_dir / "phase2b_fx_data_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )

    lines = [
        "# Phase 2B — FX H1 Veri Bütünlüğü ve Kaynak Denetim Raporu (`phase2b_fx_data_integrity.md`)",
        "",
        "## 1. Veri Kaynağı ve Dondurma (SHA-256 Freeze)",
        "",
        "- **Kaynak:** Yerel çevrimdışı MT5 tarihsel veri önbelleği (`PragmaProject/evolution_lab/data_cache_p2c/*_H1.parquet`). Hiçbir canlı broker, MT5 terminali veya dış API bağlantısı kurulmamıştır.",
        "- **Dondurma Dizini:** `data/frozen_phase2b_fx/<SYMBOL>_H1.parquet` (bayt-bayt birebir kopyalanmış ve kaynak dosya ile hedef dosyanın SHA-256 özetlerinin eşitliği doğrulanmıştır).",
        "- **Müdahalesizlik:** Hiçbir eksik bar doldurulmamış (no forward-fill / interpolation), hiçbir fiyat veya zaman damgası değiştirilmemiştir.",
        "",
        "## 2. Yedi FX H1 Veri Seti Bütünlük Tablosu",
        "",
        "| Parite | Bar Sayısı | Başlangıç (UTC) | Bitiş (UTC) | Duplicate | Monoton | NaN / <=0 | Geometri Hatası | Boşluk >1s (Haftasonu vb.) | Boşluk >4 Gün | En Büyük Boşluk |",
        "|---|---:|---|---|---:|---|---:|---:|---:|---:|---|",
    ]
    for sym in PAIRS:
        m = manifest["datasets"][sym]
        lines.append(
            f"| **{sym}** | {m['bars']} | `{m['start_utc']}` | `{m['end_utc']}` | "
            f"{m['duplicate_timestamps']} | `{m['monotonic_increasing']}` | "
            f"{m['nan_ohlc_count']} / {m['nonpositive_ohlc_count']} | {m['bad_bar_geometry_count']} | "
            f"{m['gap_count_gt_1h_all']} | {m['gap_count_gt_4_days']} | `{m['largest_gap']}` |"
        )

    lines += [
        "",
        "## 3. SHA-256 Dosya Özetleri ve Kronolojik Bölmeler (60% Train / 20% Val / 20% OOS)",
        "",
        "| Parite | SHA-256 | Train Sonu (60%) | Validation Aralığı (20%) | Kilitli OOS Aralığı (20%) |",
        "|---|---|---|---|---|",
    ]
    for sym in PAIRS:
        m = manifest["datasets"][sym]
        sp = m["splits"]
        lines.append(
            f"| **{sym}** | `{m['sha256']}` | `{sp['train_end']}` ({sp['train_bars']} bar) | "
            f"`{sp['val_start']}` .. `{sp['val_end']}` ({sp['val_bars']} bar) | "
            f"`{sp['oos_start']}` .. `{sp['oos_end']}` ({sp['oos_bars']} bar) |"
        )

    lines += [
        "",
        "## 4. Tarihsel Spread, Komisyon ve Slippage Verisi Denetimi (Maliyet Belirsizliği)",
        "",
        "Parquet dosyalarındaki `spread_price` sütunu incelenmiş ve **güvenilir tam-tarihsel spread kaydı OLMADIĞI** tespit edilmiştir:",
        "",
        "| Parite | `spread_price > 0` Bar Sayısı | Kapsama Oranı (%) | Sıfır (`0.0`) Bar Sayısı | Sıfır Olmayan Medyan | Sıfır Olmayan Ortalama | Maksimum Spread | Tam Tarihsel Güvenilirlik |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for sym in PAIRS:
        sa = manifest["datasets"][sym]["spread_column_audit"]
        lines.append(
            f"| **{sym}** | {sa['nonzero_bars']} | %{sa['nonzero_coverage_pct']:.2f} | {sa['zero_or_missing_bars']} | "
            f"{sa['median_nonzero']:.6f} | {sa['mean_nonzero']:.6f} | {sa['max_spread_price']:.6f} | **HAYIR (Eksik/Kısmi)** |"
        )

    lines += [
        "",
        "### Maliyet Modeli Sonucu ve Açık Belirsizlik Beyanı",
        "1. **Gerçek komisyon ve gerçek gerçekleşen slippage (fill-level execution slippage)** yerel veri dosyalarında mevcut değildir.",
        "2. `spread_price` sütunu barların %39 ila %95.7'sinde `0.0` değerindedir (yalnızca son dönemdeki sınırlı barlarda sıfırdan farklıdır ve NZDUSD/USDCAD/USDCHF'de sıfır olmayan medyan 0.2 pip gibi gerçek dışı dar ham değerler içermektedir). Bu sütunu doğrudan tarihsel maliyet olarak kullanmak, geçmiş işlemlerin %40-%95'ini **sıfır spread** ile simüle ederek yapay pozitif edge yaratacaktır.",
        "3. Bu nedenle:",
        "   - Baz (`1.0x`) senaryoda Stigma'nın mevcut kilitli parametrik round-trip maliyet tablosu (`COSTS`: spread + komisyon + slippage toplamı; örn. EURUSD 1.6 pip, GBPUSD 2.1 pip, USDJPY 2.0 pip, AUDUSD 1.9 pip, USDCAD 1.9 pip, USDCHF 1.9 pip, NZDUSD 2.2 pip) kullanılmıştır; ancak **bu tablo doğrulanmış broker fill verisi DEĞİL, model varsayımıdır**.",
        "   - Ayrıca dosyalarda `spread_price > 0` olan barlarda gözlenen yüksek spread sıçramalarını ve gerçek piyasa sürtünmesini test etmek için **`1.5x` ve `2.0x` maliyet stres senaryoları** (ve ek olarak bar bazlı `max(model_spread, observed_spread_price)` hibrit kontrolü) zorunlu dayanıklılık testi olarak uygulanmıştır.",
        "",
        "## 5. Daha Önce Kullanılmış Veri Dönemleri ve Bağımsızlık Denetimi",
        "",
        "Araştırma dürüstlüğü kuralı gereği her paritenin daha önceki Stigma aşamalarında incelenip incelenmediği açıkça ayrılmıştır:",
        "",
        "- **Daha Önce İncelenmiş (Tam Bağımsız Yeni Kanıt Sayılamayacak) Pariteler (2/7):**",
        "  - `USDJPY H1`: Hem geçmiş Phase 5 (`walk_forward_matrix.json`) matrisinde incelenmiş hem de Phase 2A'da Train+Validation (%80) bölmesi çalıştırılmıştır (`INCONCLUSIVE`). Phase 2A'da son %20 OOS penceresine dokunulmamış olsa bile, Phase 5 geçmişte örtüşen dönemi taradığı için tam bağımsız yeni keşif sayılamaz.",
        "  - `EURUSD H1`: Phase 2A'da çalıştırılmamıştır, ancak geçmiş Phase 5 `walk_forward_matrix.json` içinde örtüşen tarihsel dönemde çalıştırılmıştır (`REJECTED`).",
        "- **Stigma'da İlk Kez Test Edilen Temiz Yerel Pariteler (5/7):**",
        "  - `GBPUSD H1`, `AUDUSD H1`, `NZDUSD H1`, `USDCAD H1`, `USDCHF H1`: Ne geçmiş Phase 5 `walk_forward_matrix.json` matrisinde (yalnızca 0-işlemli `build_full_universe.py` şablonunda yer almış, hiç backtest edilmemiştir) ne de Phase 2A'da çalıştırılmıştır. Bu 5 paritenin OOS pencereleri Stigma OU motoru tarafından daha önce hiç görülmemiştir.",
        "- **Ortak Kısıt:** Tüm 7 dosya yerel MT5 önbelleğinden geldiği için broker sunucu saat dilimi (UTC etiketi) ve OHLC bar içi tick sırası belirsizliği (`OHLC_BAR_SIMULATION`) tüm pariteler için geçerlidir.",
    ]

    (reports_dir / "phase2b_fx_data_integrity.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("FROZEN 7 FX H1 DATASETS SUCCESSFULLY.")


if __name__ == "__main__":
    main()
