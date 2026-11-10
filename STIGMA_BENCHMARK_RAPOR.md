# STIGMA — Gölge İşlem (Live Monitor) & Makro Kapı Benchmark Raporu

- **Son Güncelleme (UTC):** `2026-11-09T17:47:20.072131+00:00`
- **Veri Kaynağı:** `C:\Users\piard\Desktop\StigmaProject\reports`
- **Kaydedilen Makro Kapı (`macro_bias_gate.json`) Snapshot Sayısı:** `1`

## 1. Genel Performans ve 5'li Benchmark Özeti

| Kategori / Metrik | Değer | Açıklama |
| :--- | :---: | :--- |
| **Kapanan Gölge İşlem** | `12` | Tamamlanan sanal (Research Simulation) işlemler |
| **1. Başarılı Girişler (`successful_entries`)** | `4` | Pozitif Net R ile kapanan işlemler |
| **2. Hatalı Girişler (`false_entries`)** | `8` | Negatif Net R ile kapanan işlemler + hata teşhisi |
| **3. Doğru Redler (`correct_rejections`)** | `857` | Ekonometrik / Seans filtresiyle elenen barlar |
| **4. Kaçan Fırsatlar (`missed_opportunities`)** | `143` | Eğim / Volatilite / Hız vetosuna takılan adaylar |
| **5. Açık Gölge İşlemler (`pending_Shadow`)** | `0` | Şu an açık takip edilen sanal işlemler |
| **Kazanma Oranı (Win Rate)** | `%33.3` | Pozitif Net R kapanış oranı |
| **Kümülatif Brüt R** | `+4.12R` | Komisyon öncesi toplam R |
| **Kümülatif Net R** | `+3.10R` | Komisyon sonrası toplam R |
| **Kümülatif Net PnL** | `+696.59 USD` | Toplam dolar bazlı net getiri |

## 2. Kapanış (`exit_reason`) ve Veto (`ENTRY_DECISION`) Dağılımı

| Kapanış / Veto Nedeni | Tip | Adet |
| :--- | :---: | :---: |
| `time_stop` | Kapanış | `9` |
| `gap_stop` | Kapanış | `1` |
| `tp2` | Kapanış | `1` |
| `breakeven_stop` | Kapanış | `1` |
| `SESSION_CLOSED` | Veto / Red | `482` |
| `STRATEGY_MODE_VETO` | Veto / Red | `381` |
| `SETUP_NOT_TRIGGERED` | Veto / Red | `139` |
| `TRENDING_SLOPE_VETO` | Veto / Red | `75` |
| `YZ_VOL_NOT_EXPANDING` | Veto / Red | `64` |
| `OU_HALFLIFE_OUT_OF_BOUNDS` | Veto / Red | `16` |
| `INSUFFICIENT_VELOCITY` | Veto / Red | `6` |
| `RANDOM_WALK_VETO` | Veto / Red | `4` |

## 3. Hatalı Girişler (`false_entries`) ve Geriye Dönük Hata Teşhisi

| Çıkış Zamanı | Sembol (TF) | Yön | Çıkış Nedeni | Brüt R | Net R | Net PnL | Makro Kapı | Hata Teşhisi |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `2026-10-20 12:15` | **USDJPY** (`M15`) | `SHORT` | `time_stop` | `+0.04R` | `-0.11R` | `-0.02 USD` | `SHORT_ONLY` | COMMISSION_DRAG_AT_TIME_STOP (Brüt R=+0.04R pozitif/yatay iken Time-Stop'ta komisyon neti negatife çevirdi: -0.11R) |
| `2026-10-20 18:15` | **NAS100** (`M15`) | `SHORT` | `time_stop` | `-0.05R` | `-0.07R` | `-11.08 USD` | `LONG_ONLY` | TIME_STOP_MEAN_REVERSION_STALL (Dinamik vade dolana kadar hedefe ulaşamadı: Brüt=-0.05R, Net=-0.07R) |
| `2026-10-20 16:00` | **BTCUSDT** (`H1`) | `SHORT` | `time_stop` | `-0.24R` | `-0.32R` | `-215.71 USD` | `NEUTRAL_RANGE` | TIME_STOP_MEAN_REVERSION_STALL (Dinamik vade dolana kadar hedefe ulaşamadı: Brüt=-0.24R, Net=-0.32R) |
| `2026-10-22 08:30` | **USDJPY** (`M15`) | `SHORT` | `gap_stop` | `-0.00R` | `-0.13R` | `-0.02 USD` | `SHORT_ONLY` | GAP_STOP_SLIPPAGE (Açılış gap'i ile stop çalıştı: Net=-0.13R) |
| `2026-10-22 11:30` | **USDJPY** (`M15`) | `SHORT` | `time_stop` | `+0.05R` | `-0.01R` | `-0.00 USD` | `SHORT_ONLY` | COMMISSION_DRAG_AT_TIME_STOP (Brüt R=+0.05R pozitif/yatay iken Time-Stop'ta komisyon neti negatife çevirdi: -0.01R) |
| `2026-10-22 12:15` | **USDJPY** (`M15`) | `SHORT` | `time_stop` | `-0.11R` | `-0.17R` | `-0.05 USD` | `SHORT_ONLY` | TIME_STOP_MEAN_REVERSION_STALL (Dinamik vade dolana kadar hedefe ulaşamadı: Brüt=-0.11R, Net=-0.17R) |
| `2026-10-22 12:45` | **USDJPY** (`M15`) | `SHORT` | `time_stop` | `+0.01R` | `-0.05R` | `-0.02 USD` | `SHORT_ONLY` | COMMISSION_DRAG_AT_TIME_STOP (Brüt R=+0.01R pozitif/yatay iken Time-Stop'ta komisyon neti negatife çevirdi: -0.05R) |
| `2026-10-22 14:15` | **USDJPY** (`M15`) | `SHORT` | `time_stop` | `+0.02R` | `-0.06R` | `-0.02 USD` | `SHORT_ONLY` | COMMISSION_DRAG_AT_TIME_STOP (Brüt R=+0.02R pozitif/yatay iken Time-Stop'ta komisyon neti negatife çevirdi: -0.06R) |

## 4. Başarılı Girişler (`successful_entries`)

| Çıkış Zamanı | Sembol (TF) | Yön | Çıkış Nedeni | Brüt R | Net R | Net PnL | Makro Kapı |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `2026-10-20 12:00` | **USDJPY** (`M15`) | `SHORT` | `time_stop` | `+0.36R` | `+0.22R` | `+0.03 USD` | `SHORT_ONLY` |
| `2026-10-29 20:00` | **BTCUSDT** (`H1`) | `SHORT` | `tp2` | `+1.57R` | `+1.49R` | `+922.86 USD` | `NEUTRAL_RANGE` |
| `2026-11-04 11:45` | **USDJPY** (`M15`) | `LONG` | `breakeven_stop` | `+1.36R` | `+1.26R` | `+0.24 USD` | `SHORT_ONLY` |
| `2026-11-04 11:00` | **USDJPY** (`H1`) | `LONG` | `time_stop` | `+1.11R` | `+1.05R` | `+0.38 USD` | `SHORT_ONLY` |

## 6. Ekonometrik / Eğim / Volatilite Vetoları (`missed_opportunities` — Son 20 Kayıt)

| Bar Zamanı | Sembol (TF) | Strateji Modu | Veto Nedeni | Makro Kapı |
| :--- | :---: | :---: | :--- | :---: |
| `2026-11-09 12:00` | **USDJPY** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-11-09 12:45` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 12:00` | **BTCUSDT** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NEUTRAL_RANGE` |
| `2026-11-09 13:00` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 13:15` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 13:30` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 13:00` | **USDJPY** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-11-09 13:45` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 13:00` | **BTCUSDT** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NEUTRAL_RANGE` |
| `2026-11-09 14:00` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 14:15` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 14:30` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 14:00` | **USDJPY** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-11-09 14:45` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 15:00` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 15:15` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 15:30` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 15:00` | **USDJPY** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-11-09 15:45` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-11-09 16:00` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
