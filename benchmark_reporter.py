"""CLI Reporter for Stigma (StigmaProject) Retrospective Benchmark & Macro Gate Records."""
from __future__ import annotations

from typing import Any

from stigma.benchmark_recorder import BenchmarkRecorder, PROJECT_ROOT


def generate_markdown_report(payload: dict[str, Any], macro_history_count: int) -> str:
    summary = payload.get("summary", {})
    cats = payload.get("categories", {})
    succ = cats.get("successful_entries", [])
    false_e = cats.get("false_entries", [])
    pending = cats.get("pending_Shadow", [])
    missed = cats.get("missed_opportunities", [])
    exit_breakdown = summary.get("exit_reasons_breakdown", {})
    rej_breakdown = summary.get("rejection_reasons_breakdown", {})

    lines = [
        "# STIGMA — Gölge İşlem (Live Monitor) & Makro Kapı Benchmark Raporu",
        "",
        f"- **Son Güncelleme (UTC):** `{payload.get('updated_at')}`",
        f"- **Veri Kaynağı:** `{payload.get('reports_dir')}`",
        f"- **Kaydedilen Makro Kapı (`macro_bias_gate.json`) Snapshot Sayısı:** `{macro_history_count}`",
        "",
        "## 1. Genel Performans ve 5'li Benchmark Özeti",
        "",
        "| Kategori / Metrik | Değer | Açıklama |",
        "| :--- | :---: | :--- |",
        f"| **Kapanan Gölge İşlem** | `{summary.get('total_closed_trades', 0)}` | Tamamlanan sanal (Research Simulation) işlemler |",
        f"| **1. Başarılı Girişler (`successful_entries`)** | `{summary.get('successful_entries_count', 0)}` | Pozitif Net R ile kapanan işlemler |",
        f"| **2. Hatalı Girişler (`false_entries`)** | `{summary.get('false_entries_count', 0)}` | Negatif Net R ile kapanan işlemler + hata teşhisi |",
        f"| **3. Doğru Redler (`correct_rejections`)** | `{summary.get('correct_rejections_count', 0)}` | Ekonometrik / Seans filtresiyle elenen barlar |",
        f"| **4. Kaçan Fırsatlar (`missed_opportunities`)** | `{summary.get('missed_opportunities_count', 0)}` | Eğim / Volatilite / Hız vetosuna takılan adaylar |",
        f"| **5. Açık Gölge İşlemler (`pending_Shadow`)** | `{summary.get('pending_shadow_count', 0)}` | Şu an açık takip edilen sanal işlemler |",
        f"| **Kazanma Oranı (Win Rate)** | `%{summary.get('win_rate_pct', 0.0):.1f}` | Pozitif Net R kapanış oranı |",
        f"| **Kümülatif Brüt R** | `{summary.get('cumulative_gross_r', 0.0):+.2f}R` | Komisyon öncesi toplam R |",
        f"| **Kümülatif Net R** | `{summary.get('cumulative_net_r', 0.0):+.2f}R` | Komisyon sonrası toplam R |",
        f"| **Kümülatif Net PnL** | `{summary.get('cumulative_net_pnl', 0.0):+.2f} USD` | Toplam dolar bazlı net getiri |",
        "",
        "## 2. Kapanış (`exit_reason`) ve Veto (`ENTRY_DECISION`) Dağılımı",
        "",
        "| Kapanış / Veto Nedeni | Tip | Adet |",
        "| :--- | :---: | :---: |",
    ]
    for reason, cnt in sorted(exit_breakdown.items(), key=lambda x: -x[1]):
        lines.append(f"| `{reason}` | Kapanış | `{cnt}` |")
    for reason, cnt in sorted(rej_breakdown.items(), key=lambda x: -x[1]):
        lines.append(f"| `{reason}` | Veto / Red | `{cnt}` |")

    lines.extend([
        "",
        "## 3. Hatalı Girişler (`false_entries`) ve Geriye Dönük Hata Teşhisi",
        "",
        "| Çıkış Zamanı | Sembol (TF) | Yön | Çıkış Nedeni | Brüt R | Net R | Net PnL | Makro Kapı | Hata Teşhisi |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ])
    if false_e:
        for item in false_e[-25:]:
            m_ctx = item.get("macro_context", {})
            diag = "; ".join(item.get("error_diagnosis", []))
            lines.append(
                f"| `{str(item.get('exit_time'))[:16]}` | **{item.get('symbol')}** (`{item.get('timeframe')}`) "
                f"| `{item.get('side')}` | `{item.get('exit_reason')}` "
                f"| `{item.get('gross_r', 0.0):+.2f}R` | `{item.get('net_r', 0.0):+.2f}R` "
                f"| `{item.get('net_pnl', 0.0):+.2f} USD` | `{m_ctx.get('gate_direction')}` | {diag} |"
            )
    else:
        lines.append("| - | - | - | - | - | - | - | - | Hatalı giriş kaydı bulunmuyor |")

    lines.extend([
        "",
        "## 4. Başarılı Girişler (`successful_entries`)",
        "",
        "| Çıkış Zamanı | Sembol (TF) | Yön | Çıkış Nedeni | Brüt R | Net R | Net PnL | Makro Kapı |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ])
    if succ:
        for item in succ[-25:]:
            m_ctx = item.get("macro_context", {})
            lines.append(
                f"| `{str(item.get('exit_time'))[:16]}` | **{item.get('symbol')}** (`{item.get('timeframe')}`) "
                f"| `{item.get('side')}` | `{item.get('exit_reason')}` "
                f"| `{item.get('gross_r', 0.0):+.2f}R` | `{item.get('net_r', 0.0):+.2f}R` "
                f"| `{item.get('net_pnl', 0.0):+.2f} USD` | `{m_ctx.get('gate_direction')}` |"
            )
    else:
        lines.append("| - | - | - | - | - | - | - | - |")

    if pending:
        lines.extend([
            "",
            "## 5. Açık Gölge İşlemler (`pending_Shadow`)",
            "",
            "| Sembol (TF) | Mod | Yön | Giriş Zamanı | Giriş Fiyatı | SL | TP1 / TP2 |",
            "| :---: | :---: | :---: | :--- | :---: | :---: | :---: |",
        ])
        for p in pending:
            lines.append(
                f"| **{p.get('symbol')}** (`{p.get('timeframe')}`) | `{p.get('strategy_mode')}` | `{p.get('side')}` "
                f"| `{str(p.get('entry_time'))[:16]}` | `{p.get('entry')}` | `{p.get('stop_loss')}` "
                f"| `{p.get('tp1')} / {p.get('tp2')}` |"
            )

    if missed:
        lines.extend([
            "",
            "## 6. Ekonometrik / Eğim / Volatilite Vetoları (`missed_opportunities` — Son 20 Kayıt)",
            "",
            "| Bar Zamanı | Sembol (TF) | Strateji Modu | Veto Nedeni | Makro Kapı |",
            "| :--- | :---: | :---: | :--- | :---: |",
        ])
        for m in missed[-20:]:
            m_ctx = m.get("macro_context", {})
            lines.append(
                f"| `{str(m.get('bar_time'))[:16]}` | **{m.get('symbol')}** (`{m.get('timeframe')}`) "
                f"| `{m.get('strategy_mode')}` | `{m.get('reason')}` | `{m_ctx.get('gate_direction')}` |"
            )

    lines.append("")
    return "\n".join(lines)


def main() -> int:
    recorder = BenchmarkRecorder()
    payload = recorder.sync()
    macro_hist_count = 0
    if recorder.macro_history_path.exists():
        macro_hist_count = sum(1 for ln in recorder.macro_history_path.read_text(encoding="utf-8").splitlines() if ln.strip())
    report_md = generate_markdown_report(payload, macro_hist_count)
    report_path = PROJECT_ROOT / "STIGMA_BENCHMARK_RAPOR.md"
    report_path.write_text(report_md, encoding="utf-8")
    print(f"[STIGMA BENCHMARK] Synced -> {recorder.benchmark_records_path}")
    print(f"[STIGMA BENCHMARK] Macro  -> {recorder.macro_records_path} (snapshots={macro_hist_count})")
    print(f"[STIGMA BENCHMARK] Report -> {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
