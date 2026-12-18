"""CLI Reporter for Stigma (StigmaProject) Retrospective Benchmark & Causal Macro Gate Records.

Phase 1 Reporting Honesty Guarantees:
- Explicitly labels all trade figures as `OHLC_PAPER_SIMULATION` (NOT broker fills or live trades).
- Reports `verified_counterfactual_correct_rejections_count` separately from
  `unverified_filter_rejections_sample_count` so vetoed bars without counterfactual
  price-path verification are never claimed as proven "correct rejections".
- Displays the `historical_attribution_audit` summary documenting legacy unattributed
  trades and pre-archive `NO_DATA` macro records.
"""
from __future__ import annotations

from typing import Any

from stigma.benchmark_recorder import BenchmarkRecorder, PROJECT_ROOT


def generate_markdown_report(payload: dict[str, Any], macro_history_count: int) -> str:
    summary = payload.get("summary", {})
    audit = payload.get("historical_attribution_audit", {})
    cats = payload.get("categories", {})
    succ = cats.get("successful_entries", [])
    false_e = cats.get("false_entries", [])
    pending = cats.get("pending_Shadow", [])
    missed = cats.get("missed_opportunities", [])
    exit_breakdown = summary.get("exit_reasons_breakdown", {})
    rej_breakdown = summary.get("rejection_reasons_breakdown", {})

    lines = [
        "# STIGMA — OHLC Gölge Simülasyon & Nedensel Makro Kapı Benchmark Raporu",
        "",
        "> **ARAŞTIRMA BÜTÜNLÜĞÜ UYARISI (PHASE 1):** Bu rapordaki tüm işlem sonuçları **OHLC Bar Simülasyonudur (`OHLC_PAPER_SIMULATION`)**; gerçek broker emir dolumu (`actual_broker_fill=False`), gerçek slipaj veya canlı hesap sonucu **değildir**. Karşı-olgusal fiyat yolu doğrulanmamış filtre vetoları kanıtlanmış başarı olarak sayılmaz.",
        "",
        f"- **Son Güncelleme (UTC):** `{payload.get('updated_at')}`",
        f"- **Çalışma Ortamı / Yürütme Modeli:** `{payload.get('execution_environment', 'OHLC_PAPER_SIMULATION_NOT_BROKER_FILLS')}`",
        f"- **Veri Kaynağı:** `{payload.get('reports_dir')}`",
        f"- **Arşivlenen Nedensel Makro Snapshot Sayısı:** `{macro_history_count}` (`macro_timestamp <= decision_timestamp` zorunlu)",
        "",
        "## 1. OHLC Simülasyon Özeti ve Karşı-Olgusal Doğrulama Durumu",
        "",
        "| Kategori / Metrik | Değer | Açıklama |",
        "| :--- | :---: | :--- |",
        f"| **Kapanan OHLC Simülasyon İşlemi** | `{summary.get('total_closed_trades', 0)}` | Gerçek broker dolumu olmayan kağıt/simülasyon işlemleri |",
        f"| **1. Pozitif Net R Simülasyon Kapanışları** | `{summary.get('successful_entries_count', 0)}` | Simülasyonda `net_r > 0` kapanan işlemler |",
        f"| **2. Negatif/Sıfır Net R Simülasyon Kapanışları** | `{summary.get('false_entries_count', 0)}` | Simülasyonda `net_r <= 0` kapanan işlemler |",
        f"| **3a. Karşı-Olgusal Doğrulanmış Doğru Redler** | `{summary.get('verified_counterfactual_correct_rejections_count', 0)}` | İleri fiyat yoluyla zarar edeceği kanıtlanmış redler |",
        f"| **3b. Doğrulanmamış Filtre Redleri (Örneklem)** | `{summary.get('unverified_filter_rejections_sample_count', 0)}` | Karşı-olgusal testi yapılmamış filtre/seans vetoları (başarı sayılmaz) |",
        f"| **4. Doğrulanmamış Potansiyel Aday Vetoları** | `{summary.get('unverified_potential_missed_opportunities_sample_count', 0)}` | Eğim / Volatilite / Hız / Makro filtresine takılan barlar |",
        f"| **5. Açık OHLC Gölge Pozisyonlar** | `{summary.get('pending_shadow_count', 0)}` | Şu an izlenen açık simülasyon kayıtları |",
        f"| **Simülasyon Kazanma Oranı (Win Rate)** | `%{summary.get('win_rate_pct', 0.0):.1f}` | Pozitif Net R kapanış oranı (OHLC modeli) |",
        f"| **Kümülatif Simülasyon Brüt R** | `{summary.get('cumulative_gross_r', 0.0):+.2f}R` | Maliyet proxy'si öncesi toplam R |",
        f"| **Kümülatif Simülasyon Net R** | `{summary.get('cumulative_net_r', 0.0):+.2f}R` | Sabit spread/komisyon/slipaj proxy'si sonrası toplam R |",
        f"| **Kümülatif Simülasyon Net PnL** | `{summary.get('cumulative_net_pnl', 0.0):+.2f} USD` | Sanal birim bazlı simülasyon getirisi |",
        "",
        "## 2. Tarihsel Atıf ve Nedensellik Denetimi (`historical_attribution_audit`)",
        "",
        "| Denetim Kalemi | Adet | Not |",
        "| :--- | :---: | :--- |",
        f"| **Tam Atıflı (Schema v3) İşlemler** | `{audit.get('fully_attributed_schema_v3_trades', 0)}` | Benzersiz `strategy_id` ve `config_hash` içeren kayıtlar |",
        f"| **Eksik Atıflı Eski (Legacy v1/v2) İşlemler** | `{audit.get('legacy_incomplete_trades', 0)}` | Bilinmeyen alanları tahmin edilmeden `null` bırakılan eski kayıtlar |",
        f"| **Nedensel Makro Eşleşen İşlemler** | `{audit.get('causal_macro_matched_trades', 0)}` | Karar anında `macro_timestamp <= decision_timestamp` şartını sağlayanlar |",
        f"| **Makro Verisi Olmayan (`NO_DATA`) Eski İşlemler** | `{audit.get('no_data_or_pre_archive_macro_trades', 0)}` | Makro arşivinden önce gerçekleştiği için gelecekten veri atanmayanlar |",
        f"| **Eksik Kimlikli Eski Veto Satırları** | `{audit.get('legacy_unattributed_rejection_rows', 0)}` | Eski log formatından kalan `strategy_id=null` satırlar |",
        "",
        "## 3. Kapanış (`exit_reason`) ve Filtre Veto (`ENTRY_DECISION`) Dağılımı",
        "",
        "| Kapanış / Filtre Nedeni | Tip | Adet |",
        "| :--- | :---: | :---: |",
    ]
    for reason, cnt in sorted(exit_breakdown.items(), key=lambda x: -x[1]):
        lines.append(f"| `{reason}` | Simülasyon Kapanışı | `{cnt}` |")
    for reason, cnt in sorted(rej_breakdown.items(), key=lambda x: -x[1]):
        lines.append(f"| `{reason}` | Filtre Vetosu (Doğrulanmamış) | `{cnt}` |")

    lines.extend([
        "",
        "## 4. Negatif/Sıfır Net R Simülasyon Kapanışları (Son 25 Kayıt)",
        "",
        "| Çıkış Zamanı | Strategy ID / Sembol (TF) | Yön | Çıkış Nedeni | Brüt R | Net R | Makro Durumu | Teşhis |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ])
    if false_e:
        for item in false_e[-25:]:
            m_ctx = item.get("macro_context", {})
            diag = "; ".join(item.get("error_diagnosis", []))
            sid_disp = item.get("strategy_id") or f"{item.get('symbol')} ({item.get('timeframe') or 'UNKNOWN_TF'}) [LEGACY]"
            lines.append(
                f"| `{str(item.get('exit_time'))[:16]}` | `{sid_disp}` "
                f"| `{item.get('side')}` | `{item.get('exit_reason')}` "
                f"| `{item.get('gross_r', 0.0):+.2f}R` | `{item.get('net_r', 0.0):+.2f}R` "
                f"| `{m_ctx.get('gate_direction')}` | {diag} |"
            )
    else:
        lines.append("| - | - | - | - | - | - | - | Kayıt bulunmuyor |")

    lines.extend([
        "",
        "## 5. Pozitif Net R Simülasyon Kapanışları (Son 25 Kayıt)",
        "",
        "| Çıkış Zamanı | Strategy ID / Sembol (TF) | Yön | Çıkış Nedeni | Brüt R | Net R | Makro Durumu |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    if succ:
        for item in succ[-25:]:
            m_ctx = item.get("macro_context", {})
            sid_disp = item.get("strategy_id") or f"{item.get('symbol')} ({item.get('timeframe') or 'UNKNOWN_TF'}) [LEGACY]"
            lines.append(
                f"| `{str(item.get('exit_time'))[:16]}` | `{sid_disp}` "
                f"| `{item.get('side')}` | `{item.get('exit_reason')}` "
                f"| `{item.get('gross_r', 0.0):+.2f}R` | `{item.get('net_r', 0.0):+.2f}R` "
                f"| `{m_ctx.get('gate_direction')}` |"
            )
    else:
        lines.append("| - | - | - | - | - | - | - |")

    if pending:
        lines.extend([
            "",
            "## 6. Açık OHLC Gölge Pozisyonlar (`pending_Shadow`)",
            "",
            "| Strategy ID | Sembol (TF) | Mod | Yön | Giriş Zamanı | Giriş Fiyatı | SL | TP1 / TP2 |",
            "| :--- | :---: | :---: | :---: | :--- | :---: | :---: | :---: |",
        ])
        for p in pending:
            lines.append(
                f"| `{p.get('strategy_id') or p.get('key')}` | **{p.get('symbol')}** (`{p.get('timeframe')}`) "
                f"| `{p.get('strategy_mode')}` | `{p.get('side')}` "
                f"| `{str(p.get('entry_time'))[:16]}` | `{p.get('entry')}` | `{p.get('stop_loss')}` "
                f"| `{p.get('tp1')} / {p.get('tp2')}` |"
            )

    if missed:
        lines.extend([
            "",
            "## 7. Filtreye Takılan Aday Barlar (Karşı-Olgusal Doğrulanmamış — Son 20 Kayıt)",
            "",
            "| Bar Zamanı | Sembol (TF) | Strateji Modu | Veto Nedeni | Nedensel Makro Durumu |",
            "| :--- | :---: | :---: | :--- | :---: |",
        ])
        for m in missed[-20:]:
            m_ctx = m.get("macro_context", {})
            lines.append(
                f"| `{str(m.get('bar_time'))[:16]}` | **{m.get('symbol')}** (`{m.get('timeframe') or 'UNKNOWN'}`) "
                f"| `{m.get('strategy_mode')}` | `{m.get('reason')}` | `{m_ctx.get('gate_direction')}` |"
            )

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    recorder = BenchmarkRecorder()
    payload = recorder.sync()
    macro_hist_count = len(recorder._load_macro_timeline())
    report_md = generate_markdown_report(payload, macro_hist_count)
    report_path = PROJECT_ROOT / "STIGMA_BENCHMARK_RAPOR.md"
    report_path.write_text(report_md, encoding="utf-8")
    print(f"[STIGMA BENCHMARK] Synced -> {recorder.benchmark_records_path}")
    print(f"[STIGMA BENCHMARK] Macro  -> {recorder.macro_records_path} (causal_snapshots={macro_hist_count})")
    print(f"[STIGMA BENCHMARK] Report -> {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
