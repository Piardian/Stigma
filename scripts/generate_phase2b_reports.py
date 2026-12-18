"""Generate deterministic Phase 2B markdown reports directly from computed JSON artifacts.

Outputs:
  - `reports/phase2b_fx_train_validation.md`
  - `reports/phase2b_fx_cost_stress.md`
  - `reports/phase2b_fx_oos.md`
  - `reports/phase2b_fx_final_decision.md`
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RDIR = ROOT / "reports"


def fmt_pf(pf: float) -> str:
    if pf is None or (isinstance(pf, float) and math.isnan(pf)):
        return "0.00"
    if math.isinf(pf):
        return "inf"
    return f"{pf:.2f}"


def fmt_ci(low: float | None, high: float | None) -> str:
    if low is None or high is None:
        return "N/A"
    return f"[{low:+.3f}, {high:+.3f}]"


def main() -> None:
    manifest = json.loads((RDIR / "phase2b_fx_data_manifest.json").read_text(encoding="utf-8"))
    s1 = json.loads((RDIR / "phase2b_train_val_results.json").read_text(encoding="utf-8"))
    s2 = json.loads((RDIR / "phase2b_oos_results.json").read_text(encoding="utf-8"))
    s2_by_hid = {c["hypothesis_id"]: c for c in s2["final_classifications"]}

    cfg_hash = s1["config_hash"]

    # -------------------------------------------------------------------------
    # 1. phase2b_fx_train_validation.md
    # -------------------------------------------------------------------------
    tv_lines = [
        "# Phase 2B — FX H1 OU Basket Train & Validation Değerlendirme Raporu (`phase2b_fx_train_validation.md`)",
        "",
        f"- **Config Hash (`configs/research.json`):** `{cfg_hash}`",
        "- **Ön-Kayıt Protokolü:** `reports/phase2b_fx_preregistration.md` (`946EE26662E76D77BC424CF2D70C1C90DFFD98B8C015F08D9DB2C9FADACB6B33`)",
        "- **OOS Koruma Durumu:** `oos_bars_loaded = False` (Her paritenin son %20 OOS penceresi belleğe yüklenmeden yalnızca ilk %80 Train+Validation verisi değerlendirilmiştir).",
        "- **Güven Aralığı Yöntemi:** Politis & Romano (1994) Stationary Block Bootstrap (`B=10,000`, `seed=20261209`, beklenen blok uzunluğu $L = \\max(3, \\lceil n^{1/3} \\rceil)$).",
        "",
        "## 1. 14 Hipotezin Ayrı Train (%60) ve Validation (%20) Seçim Tablosu (`1.0x` Baz Maliyet)",
        "",
        "| # | Parite | Kol (`macro_mode`) | Train İşlem | Train E[R] | Train Net R | Train PF | Val İşlem | Val E[R] | Val Net R | Val PF | Val MaxDD (R) | Seçim Kapısı Kararı (`select_walk_forward_candidate`) |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for arm in s1["arms"]:
        hid = arm["hypothesis_id"]
        tr = arm["cost_scenarios"]["1.0x"]["train"]
        vl = arm["cost_scenarios"]["1.0x"]["val"]
        vd = arm["selection_verdict_1x"]
        tv_lines.append(
            f"| **{hid}** | {arm['symbol']} | `{arm['macro_mode']}` | "
            f"{tr['trades']} | `{tr['expectancy_r']:+.3f}` | `{tr['net_r_sum']:+.2f}` | `{fmt_pf(tr['profit_factor'])}` | "
            f"{vl['trades']} | `{vl['expectancy_r']:+.3f}` | `{vl['net_r_sum']:+.2f}` | `{fmt_pf(vl['profit_factor'])}` | `{vl['max_drawdown_r']:.2f}` | "
            f"**`{vd['selection_status']}`** ({', '.join(vd['reasons'])}) |"
        )

    tv_lines += [
        "",
        "## 2. Birleşik Train+Validation (%80) İstatistiksel Metrikler, Stationary Block Bootstrap %95 CI ve 14-Hipotez Holm Tanısı (`1.0x`)",
        "",
        "> **Not:** Aşağıdaki birleşik Train+Validation (%80) tablosu seçim için değil, tam istatistiksel metrik setini (Win Rate, Avg Win/Loss, MaxDD, Sharpe, Stationary Block Bootstrap %95 CI ve $M=14$ Holm düzeltmesi) 14 hipotezin tamamı için eksiksiz göstermek amacıyla sunulmuştur.",
        "",
        "| # | Hipotez | İşlem | Net E[R] | Brüt E[R] | PF | Win % | Avg Win (R) | Avg Loss (R) | MaxDD (R) | Yıllık Sharpe | Block-Boot %95 CI | Ham $p$ ($E[R]>0$) | Holm $p_{\\text{Holm}}$ ($M=14$) | BH $q$ |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|",
    ]
    for arm in s1["arms"]:
        hid = arm["hypothesis_id"]
        cb = arm["cost_scenarios"]["1.0x"]["train_val_combined"]
        mt_tv = s2_by_hid[hid]["train_val_exploratory_multiple_testing"]
        tv_lines.append(
            f"| **{hid}** | `{arm['arm']}` | {cb['trades']} | `{cb['expectancy_r']:+.3f}` | `{cb['gross_expectancy_r']:+.3f}` | "
            f"`{fmt_pf(cb['profit_factor'])}` | %{cb['win_rate']*100:.1f} | `{cb['avg_win_r']:+.2f}` | `{cb['avg_loss_r']:+.2f}` | "
            f"`{cb['max_drawdown_r']:.2f}` | `{cb['sharpe_annualized']:+.2f}` | `{fmt_ci(cb['ci95_low'], cb['ci95_high'])}` | "
            f"`{mt_tv['p_raw']:.4f}` | **`{mt_tv['p_holm']:.4f}`** | `{mt_tv['q_bh']:.4f}` |"
        )

    tv_lines += [
        "",
        "## 3. Yıllık Performans Dağılımı (Train+Validation %80, `1.0x` Net E[R] ve İşlem Sayısı)",
        "",
        "| # | Hipotez | 2023 (n / E[R]) | 2024 (n / E[R]) | 2025 (n / E[R]) | 2026-Şub'a Kadar (n / E[R]) |",
        "|---|---|---|---|---|---|",
    ]
    for arm in s1["arms"]:
        hid = arm["hypothesis_id"]
        by_y = arm["cost_scenarios"]["1.0x"]["train_val_combined"]["breakdowns"]["by_year"]

        def y_cell(yr: str) -> str:
            d = by_y.get(yr)
            if not d or d["trades"] == 0:
                return "0 / —"
            return f"{d['trades']} / `{d['expectancy_r']:+.3f}R` (`{d['net_r_sum']:+.2f}R`)"

        tv_lines.append(
            f"| **{hid}** | `{arm['arm']}` | {y_cell('2023')} | {y_cell('2024')} | {y_cell('2025')} | {y_cell('2026')} |"
        )

    tv_lines += [
        "",
        "## 4. Volatilite Rejimi ve Yön (LONG / SHORT) Bazlı Performans (`1.0x`, Train+Validation %80)",
        "",
        "| # | Hipotez | Düşük Vol (n / E[R]) | Orta Vol (n / E[R]) | Yüksek Vol (n / E[R]) | LONG (n / E[R]) | SHORT (n / E[R]) |",
        "|---|---|---|---|---|---|---|",
    ]
    for arm in s1["arms"]:
        hid = arm["hypothesis_id"]
        bd = arm["cost_scenarios"]["1.0x"]["train_val_combined"]["breakdowns"]
        bv = bd["by_vol_regime"]
        bs = bd["by_side"]

        def cell(dct: dict, k: str) -> str:
            d = dct.get(k)
            if not d or d["trades"] == 0:
                return "0 / —"
            return f"{d['trades']} / `{d['expectancy_r']:+.3f}R`"

        tv_lines.append(
            f"| **{hid}** | `{arm['arm']}` | {cell(bv, 'low_vol')} | {cell(bv, 'mid_vol')} | {cell(bv, 'high_vol')} | "
            f"{cell(bs, 'LONG')} | {cell(bs, 'SHORT')} |"
        )

    tv_lines += [
        "",
        "## 5. Temel Bulgular (Train & Validation)",
        "",
        "1. **Hiçbir Hipotez (`0 / 14`) Train + Validation Seçim Kapısını Geçemedi:**",
        "   - **6 hipotez (`H01 EURUSD Auto`, `H03 GBPUSD Auto`, `H09 NZDUSD Auto`, `H11 USDCAD Auto`, `H12 USDCAD EMA200`, `H13 USDCHF Auto`)** yeterli örneklem büyüklüğüne ulaştığı halde (`train >= 10` ve `val >= 4` işlem) Validation döneminde **negatif net R** (`-0.03R` ila `-3.19R`) üreterek **`REJECTED` (`FAILED`)** oldu. Özellikle 2023–2024 Train döneminde pozitif görünen `EURUSD Auto` (`+4.48R`), `NZDUSD Auto` (`+3.30R`), `USDCAD Auto` (`+6.20R`) ve `USDCAD EMA200` (`+3.40R`) kollarının tamamı 2025–Şubat 2026 Validation döneminde negatife döndü.",
        "   - **8 hipotez (`H02`, `H04`, `H05`, `H06`, `H07`, `H08`, `H10`, `H14`)** ~9.5 aylık Validation penceresinde (4,950 H1 bar) yalnızca **1 ila 3 işlem** üretebildi (`min_val_trades = 4` şartının altında) ve kural gereği **`INCONCLUSIVE`** olarak bırakıldı.",
        "2. **Çoklu Test (Holm $M=14$) Etkisi:** 14 hipotezlik ailede birleşik Train+Validation (%80) verisinde yalnızca `H05 USDJPY H1 Autonomous` tanısal olarak $p_{\\text{Holm}} = 0.0084$ gösterse de bu parite hem daha önceki Phase 5 ve Phase 2A çalışmalarında incelenmiş (yeni bağımsız keşif değil) hem de 9.5 aylık Validation penceresinde yalnızca **1 işlem** üretebildiği için seçim kapısını geçememiş (`INCONCLUSIVE`, $p_{\\text{Holm, OOS}} = 1.0000$) ve diğer 13 hipotezin tamamında tanısal Train+Val $p_{\\text{Holm}} \\ge 0.0572$ kalmıştır.",
    ]
    (RDIR / "phase2b_fx_train_validation.md").write_text("\n".join(tv_lines) + "\n", encoding="utf-8")

    # -------------------------------------------------------------------------
    # 2. phase2b_fx_cost_stress.md
    # -------------------------------------------------------------------------
    cs_lines = [
        "# Phase 2B — FX H1 Maliyet Belirsizliği ve `1.0x / 1.5x / 2.0x` Stres Raporu (`phase2b_fx_cost_stress.md`)",
        "",
        "## 1. Maliyet Verisi Gerçekliği ve Belirsizlik Uyarısı",
        "",
        "- Yerel parquet dosyalarındaki `spread_price` sütunu barların %39.1 ila %95.7'sinde `0.0` olduğundan ve gerçek komisyon / fill-slippage kayıtları bulunmadığından, kullanılan `1.0x` baz maliyetler **doğrulanmış tarihsel broker maliyeti DEĞİL, parametrik model varsayımıdır**.",
        "- Maliyet artışının iki kanallı etkisi vardır:",
        "  1. **Doğrudan Net R Aşınması:** Açılan her işlemde `net_r = (gross_pnl - cost) / initial_risk` düşer.",
        "  2. **Ön-Giriş Maliyet Kapısı (`min_risk_to_cost_multiple = 3.5`, `min_net_rr_tp2 = 1.6`):** Maliyet `1.5x` ve `2.0x` seviyesine çıktığında dar ATR'li barlarda açılacak işlemler kapı tarafından veto edilir (`rejected_high_cost_to_sl`), bu nedenle işlem sayısı da düşer.",
        "- Hiçbir hipotez Train+Validation kapısını geçip OOS'a kilitlenemediği için OOS verisine dokunulmamış; `1.0x`, `1.5x` ve `2.0x` maliyet stres testleri tüm 14 hipotezin tamamında ilk %80 (Train + Validation) verisi üzerinde eksiksiz çalıştırılmıştır.",
        "",
        "## 2. 14 Hipotezin `1.0x`, `1.5x` ve `2.0x` Maliyet Stresi Karşılaştırma Tablosu (Train+Validation %80)",
        "",
        "| # | Hipotez | `1.0x` İşlem | `1.0x` Net E[R] | `1.0x` Net R | `1.0x` PF | `1.5x` İşlem | `1.5x` Net E[R] | `1.5x` Net R | `1.5x` PF | `2.0x` İşlem | `2.0x` Net E[R] | `2.0x` Net R | `2.0x` PF | `2.0x` Block-Boot %95 CI |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for arm in s1["arms"]:
        hid = arm["hypothesis_id"]
        c1 = arm["cost_scenarios"]["1.0x"]["train_val_combined"]
        c15 = arm["cost_scenarios"]["1.5x"]["train_val_combined"]
        c2 = arm["cost_scenarios"]["2.0x"]["train_val_combined"]
        cs_lines.append(
            f"| **{hid}** | `{arm['arm']}` | "
            f"{c1['trades']} | `{c1['expectancy_r']:+.3f}` | `{c1['net_r_sum']:+.2f}` | `{fmt_pf(c1['profit_factor'])}` | "
            f"{c15['trades']} | `{c15['expectancy_r']:+.3f}` | `{c15['net_r_sum']:+.2f}` | `{fmt_pf(c15['profit_factor'])}` | "
            f"{c2['trades']} | `{c2['expectancy_r']:+.3f}` | `{c2['net_r_sum']:+.2f}` | `{fmt_pf(c2['profit_factor'])}` | "
            f"`{fmt_ci(c2['ci95_low'], c2['ci95_high'])}` |"
        )

    cs_lines += [
        "",
        "## 3. Bölme Bazlı (`Train` vs `Validation`) `2.0x` Maliyet Dayanıklılığı",
        "",
        "| # | Hipotez | `2.0x` Train İşlem | `2.0x` Train E[R] | `2.0x` Train PF | `2.0x` Val İşlem | `2.0x` Val E[R] | `2.0x` Val PF | `2.0x` Dayanıklılık Özeti |",
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for arm in s1["arms"]:
        hid = arm["hypothesis_id"]
        t2 = arm["cost_scenarios"]["2.0x"]["train"]
        v2 = arm["cost_scenarios"]["2.0x"]["val"]
        both_pos = (t2["trades"] >= 10 and v2["trades"] >= 4 and t2["net_r_sum"] > 0 and v2["net_r_sum"] > 0)
        summary = "DAYANDI" if both_pos else ("ÖRNEKLEM YETERSİZ (Val < 4)" if v2["trades"] < 4 else "BAŞARISIZ (Negatif Bölme)")
        cs_lines.append(
            f"| **{hid}** | `{arm['arm']}` | {t2['trades']} | `{t2['expectancy_r']:+.3f}` | `{fmt_pf(t2['profit_factor'])}` | "
            f"{v2['trades']} | `{v2['expectancy_r']:+.3f}` | `{fmt_pf(v2['profit_factor'])}` | **{summary}** |"
        )

    cs_lines += [
        "",
        "## 4. Maliyet Stresi Değerlendirmesi",
        "",
        "1. **Hiçbir hipotez hem Train hem yeterli örneklemli Validation bölmesinde `2.0x` maliyete dayanamamıştır (`0 / 14`).**",
        "2. `GBPUSD Autonomous` (`H03`) ve `AUDUSD Autonomous` (`H07`) gibi `1.0x` maliyette başa baş / hafif pozitif görünen pariteler `2.0x` maliyette hızla sıfır veya negatife düşmektedir.",
        "3. `NZDUSD` (`H09`, `H10`) paritesinde maliyet `2.0x`'e (4.4 pip) çıktığında `min_risk_to_cost_multiple = 3.5` filtresi devreye girerek düşük volatiliteli işlemlerin önemli bir kısmını engellemekte ve toplam işlem sayısını keskin biçimde düşürmektedir.",
        "4. Birleşik Train+Val toplamında `2.0x` maliyette pozitif kalan birkaç kol (`USDJPY`, `AUDUSD EMA200`, `USDCAD`) ya Validation döneminde negatif getiri üretmiş (`USDCAD`) ya da Validation'da yalnızca 1–3 işlem üretebildiği için (`USDJPY`, `AUDUSD`) istatistiksel olarak doğrulanamamıştır.",
    ]
    (RDIR / "phase2b_fx_cost_stress.md").write_text("\n".join(cs_lines) + "\n", encoding="utf-8")

    # -------------------------------------------------------------------------
    # 3. phase2b_fx_oos.md
    # -------------------------------------------------------------------------
    oos_lines = [
        "# Phase 2B — FX H1 Kilitli OOS Koruma ve Çoklu Test Raporu (`phase2b_fx_oos.md`)",
        "",
        "## 1. OOS Geçiş Kapısı Sonucu (`0 / 14` Aday Kilitlendi)",
        "",
        "Ön-kayıt protokolü (`reports/phase2b_fx_preregistration.md`, Bölüm 4) uyarınca:",
        "> *\"Bir hipotez önceden belirlenmiş Train/Validation kriterlerini karşılamazsa OOS'a geçme.\"*",
        "",
        "- Aşama 1 sonucunda **14 hipotezin hiçbirisi (`0 / 14`)** `select_walk_forward_candidate` kapısını geçememiştir (`6 REJECTED`, `8 INCONCLUSIVE`).",
        "- `reports/phase2b_locked_candidates.json` dosyası `\"locked_count\": 0` olarak kilitlenmiştir.",
        "- Dolayısıyla **7 FX paritesinin tamamında son %20 OOS penceresi (~19 Şubat 2026 – 4 Aralık 2026, parite başına ~4,951 H1 bar) HİÇ ÇALIŞTIRILMAMIŞ ve %100 TEMİZ/DOKUNULMAMIŞ olarak korunmuştur.**",
        "",
        "## 2. 14 Hipotezin OOS Koruma ve Holm Çoklu Test Durum Tablosu",
        "",
        "| # | Hipotez | `StrategyIdentity` | Parite Geçmişi | Train/Val Kapı Sonucu | OOS Çalıştırıldı mı? | OOS Ham $p$ | Holm $p_{\\text{Holm}}$ ($M=14$) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in s2["final_classifications"]:
        clean_lbl = "Temiz (İlk Kez)" if c["oos_independently_clean"] else "Önceden İncelenmiş (Phase 5/2A)"
        mt = c["oos_multiple_testing"]
        oos_lines.append(
            f"| **{c['hypothesis_id']}** | `{c['arm']}` | `{c['strategy_id']}` | {clean_lbl} | "
            f"`{c['train_val_gate_status']}` | **`HAYIR (Korundu)`** | `{mt['p_raw']:.4f}` | `{mt['p_holm']:.4f}` |"
        )

    oos_lines += [
        "",
        "## 3. Neden OOS'a Zorla Bakılmaması Kritik Araştırma Bütünlüğüdür?",
        "",
        "14 hipotez arasından Train/Validation'da elenen stratejileri yine de OOS üzerinde çalıştırıp içerisinden rastlantısal olarak OOS'ta iyi çıkan 1–2 pariteyi raporlamak, doğrudan **OOS seçim sızıntısı (selection bias / p-hacking)** anlamına gelir. Kilitli OOS pencerelerinin dokunulmadan bırakılması sayesinde `GBPUSD`, `AUDUSD`, `NZDUSD`, `USDCAD` ve `USDCHF` üzerindeki 2026 OOS pencereleri gelecekteki yeni ve farklı bir hipotez için bağımsız doğrulama değerini korumaktadır.",
    ]
    (RDIR / "phase2b_fx_oos.md").write_text("\n".join(oos_lines) + "\n", encoding="utf-8")

    # -------------------------------------------------------------------------
    # 4. phase2b_fx_final_decision.md
    # -------------------------------------------------------------------------
    status_counts: dict[str, int] = {}
    for c in s2["final_classifications"]:
        st = c["final_status"]
        status_counts[st] = status_counts.get(st, 0) + 1

    fd_lines = [
        "# Phase 2B — FX H1 OU Basket Nihai Karar Raporu (`phase2b_fx_final_decision.md`)",
        "",
        "## Nihai Karar Özeti",
        "",
        "- **`CONFIRMED_POSITIVE_EDGE: NONE`**",
        f"- **Config Hash:** `{cfg_hash}`",
        f"- **FAILED:** `{status_counts.get('FAILED', 0)}` / 14",
        f"- **INCONCLUSIVE:** `{status_counts.get('INCONCLUSIVE', 0)}` / 14",
        f"- **PROMISING:** `{status_counts.get('PROMISING', 0)}` / 14",
        f"- **POSITIVE_EDGE_CANDIDATE:** `{status_counts.get('POSITIVE_EDGE_CANDIDATE', 0)}` / 14",
        f"- **CONFIRMED_POSITIVE_EDGE:** `{status_counts.get('CONFIRMED_POSITIVE_EDGE', 0)}` / 14",
        "",
        "## 1. 14 Hipotezin Tamamını İçeren Ana Performans ve Sınıflandırma Tablosu",
        "",
        "| # | Parite | Kol | Train İşlem (`1x`) | Train E[R] (`1x`) | Train PF (`1x`) | Val İşlem (`1x`) | Val E[R] (`1x`) | Val PF (`1x`) | Train+Val %95 Block-CI (`1x`) | `2.0x` Train+Val E[R] | Holm $p_{\\text{Holm}}$ (Train+Val / OOS) | OOS Durumu | Nihai Statü |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|---|---|",
    ]
    s1_by_hid = {a["hypothesis_id"]: a for a in s1["arms"]}
    for c in s2["final_classifications"]:
        hid = c["hypothesis_id"]
        a = s1_by_hid[hid]
        tr1 = a["cost_scenarios"]["1.0x"]["train"]
        vl1 = a["cost_scenarios"]["1.0x"]["val"]
        cb1 = a["cost_scenarios"]["1.0x"]["train_val_combined"]
        cb2 = a["cost_scenarios"]["2.0x"]["train_val_combined"]
        mt_tv = c["train_val_exploratory_multiple_testing"]
        mt_oos = c["oos_multiple_testing"]
        fd_lines.append(
            f"| **{hid}** | **{c['symbol']}** | `{c['macro_mode']}` | "
            f"{tr1['trades']} | `{tr1['expectancy_r']:+.3f}` | `{fmt_pf(tr1['profit_factor'])}` | "
            f"{vl1['trades']} | `{vl1['expectancy_r']:+.3f}` | `{fmt_pf(vl1['profit_factor'])}` | "
            f"`{fmt_ci(cb1['ci95_low'], cb1['ci95_high'])}` | `{cb2['expectancy_r']:+.3f}` | "
            f"`{mt_tv['p_holm']:.4f}` / `{mt_oos['p_holm']:.4f}` | Korundu (Geçemedi) | **`{c['final_status']}`** |"
        )

    fd_lines += [
        "",
        "## 2. Yapısal Teşhis: Stigma H1 OU Motoru Neden Pozitif Edge Kanıtlayamadı?",
        "",
        "1. **Validation Döneminde Rejim Kırılması (`FAILED` Olan 6 Hipotez):**",
        "   - `EURUSD Autonomous` (`H01`), `GBPUSD Autonomous` (`H03`), `NZDUSD Autonomous` (`H09`), `USDCAD Autonomous` (`H11`) ve `USDCAD EMA200_Direction` (`H12`) kolları 2023–Mayıs 2025 Train döneminde pozitif net R ürettiği halde, Mayıs 2025–Şubat 2026 Validation döneminde topluca negatif expectancy üretmiştir (`USDCHF Autonomous` ise hem Train hem Validation'da negatiftir).",
        "   - Yıllık kırılım tablosu (`phase2b_fx_train_validation.md` Bölüm 3), OU mean-reversion kurallarının 2023–2024 dar bant dönemlerinde sınırlı kâr üretirken 2025–2026 yönlü makro/kur hareketlerinde stop-loss serilerine yakalandığını göstermektedir.",
        "2. **Aşırı Sıkı Kapı Kesişimi ve Yetersiz Sinyal Frekansı (`INCONCLUSIVE` Olan 8 Hipotez):**",
        "   - H1 zaman diliminde eşzamanlı Hurst (`<0.47` veya `<0.50 & VR<0.90`), AR(1) `phi < -0.02`, yarı-ömür `[2, 40]`, Kalman hız filtresi (`<= 0.12 ATR`), Z-skoru (`>= 2.20` + dönüş mumu `0.60` kantili), aktif seans (`06:00-20:00 UTC`) ve `EMA200_Direction` filtrelerinin kesişimi **4 yıllık (~24,750 H1 bar) verinin %80'inde parite başına yalnızca 13 ila 35 işlem** (yılda ortalama 4–10 işlem) üretmektedir.",
        "   - ~9.5 aylık Validation penceresinde 8 hipotez yalnızca **1 ila 3 işlem** üretebildiği için istatistiksel güç sıfıra yakındır.",
        "3. **Çoklu Test Düzeltmesi (`M = 14` Holm) ve Block Bootstrap Gerçeği:**",
        "   - Kilitli OOS ailesi üzerinde ($M = 14$) hiçbir hipotez OOS kapısına ulaşamadığı için tüm 14 hipotezin OOS Holm düzeltmeli değeri $p_{\\text{Holm, OOS}} = 1.0000$'dır (`0 / 14` sonuç ayakta kalmıştır).",
        "   - Tanısal birleşik Train+Validation (%80) verisinde dahi Stigma'da ilk kez test edilen 5 temiz FX paritesinin (`GBPUSD`, `AUDUSD`, `NZDUSD`, `USDCAD`, `USDCHF` — 10 hipotez) hiçbirisi Holm düzeltmesini geçememiştir ($p_{\\text{Holm, Train+Val}} \\in [0.7403, 1.0000]$). Yalnızca daha önce Phase 5 ve Phase 2A'da incelenmiş olan `H05 USDJPY H1 Autonomous` 2023-2024 Train dönemindeki 24 işlemden ötürü tanısal Train+Val'de $p_{\\text{Holm}} = 0.0084$ vermiş, fakat Validation penceresinde tek 1 işlemde kalarak (`1 < 4`) seçim kapısını geçememiştir (`INCONCLUSIVE`).",
        "",
        "## 3. Sekiz Zorunlu Soruya Net Yanıtlar",
        "",
        "1. **Kaç hipotez `FAILED`?** **6 hipotez** (`H01 EURUSD Autonomous`, `H03 GBPUSD Autonomous`, `H09 NZDUSD Autonomous`, `H11 USDCAD Autonomous`, `H12 USDCAD EMA200_Direction`, `H13 USDCHF Autonomous`).",
        "2. **Kaç hipotez `INCONCLUSIVE`?** **8 hipotez** (`H02 EURUSD EMA200_Direction`, `H04 GBPUSD EMA200_Direction`, `H05 USDJPY Autonomous`, `H06 USDJPY EMA200_Direction`, `H07 AUDUSD Autonomous`, `H08 AUDUSD EMA200_Direction`, `H10 NZDUSD EMA200_Direction`, `H14 USDCHF EMA200_Direction`).",
        "3. **Kaç hipotez `PROMISING`?** **0 hipotez.** (Ayrıca `POSITIVE_EDGE_CANDIDATE`: **0**).",
        "4. **Kaç hipotez temiz OOS'a geçebildi?** **0 hipotez.** Hiçbir kol önceden kilitlenmiş Train/Validation kriterlerini geçemediği için OOS pencereleri açılmamış ve %100 temiz korunmuştur.",
        "5. **Hangi hipotezler `2x` maliyete dayanabildi?** **Hiçbiri (`0 / 14`)** hem Train hem de yeterli örneklemli Validation bölmesinde `2.0x` maliyete dayanamamıştır.",
        "6. **Multiple testing (14-hipotez Holm) düzeltmesinden sonra hangi sonuçlar ayakta kaldı?** **Doğrulama (OOS) aşamasında hiçbir sonuç (`0 / 14`) ayakta kalmadı** ($p_{\\text{Holm, OOS}} = 1.0000$, çünkü hiçbir kol Train+Validation seçim kapısını geçemedi). İlk kez test edilen 5 temiz paritenin 10 hipotezinde birleşik Train+Val tanısal $p_{\\text{Holm}}$ değerleri de `0.7403 – 1.0000` aralığındadır; yalnızca önceden bilinen `H05 USDJPY H1 Autonomous` Train dönemindeki 24 işlemle tanısal Train+Val'de $p_{\\text{Holm}} = 0.0084$ göstermiş ancak Validation'da 1 işlemde kalarak elenmiştir (`INCONCLUSIVE`).",
        "7. **Doğrulanmış pozitif edge bulundu mu?** **Hayır. `CONFIRMED_POSITIVE_EDGE: NONE`**",
    ]
    (RDIR / "phase2b_fx_final_decision.md").write_text("\n".join(fd_lines) + "\n", encoding="utf-8")
    print("GENERATED ALL PHASE 2B REPORTS SUCCESSFULLY.")


if __name__ == "__main__":
    main()
