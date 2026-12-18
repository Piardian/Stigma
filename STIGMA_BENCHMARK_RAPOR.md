# STIGMA — OHLC Gölge Simülasyon & Nedensel Makro Kapı Benchmark Raporu

> **ARAŞTIRMA BÜTÜNLÜĞÜ UYARISI (PHASE 1):** Bu rapordaki tüm işlem sonuçları **OHLC Bar Simülasyonudur (`OHLC_PAPER_SIMULATION`)**; gerçek broker emir dolumu (`actual_broker_fill=False`), gerçek slipaj veya canlı hesap sonucu **değildir**. Karşı-olgusal fiyat yolu doğrulanmamış filtre vetoları kanıtlanmış başarı olarak sayılmaz.

- **Son Güncelleme (UTC):** `2026-12-09T08:30:10.546509+00:00`
- **Çalışma Ortamı / Yürütme Modeli:** `OHLC_PAPER_SIMULATION_NOT_BROKER_FILLS`
- **Veri Kaynağı:** `C:\Users\piard\Documents\antigravity\calm-mendeleev\stigma-phase1\reports`
- **Arşivlenen Nedensel Makro Snapshot Sayısı:** `253` (`macro_timestamp <= decision_timestamp` zorunlu)

## 1. OHLC Simülasyon Özeti ve Karşı-Olgusal Doğrulama Durumu

| Kategori / Metrik | Değer | Açıklama |
| :--- | :---: | :--- |
| **Kapanan OHLC Simülasyon İşlemi** | `172` | Gerçek broker dolumu olmayan kağıt/simülasyon işlemleri |
| **1. Pozitif Net R Simülasyon Kapanışları** | `83` | Simülasyonda `net_r > 0` kapanan işlemler |
| **2. Negatif/Sıfır Net R Simülasyon Kapanışları** | `89` | Simülasyonda `net_r <= 0` kapanan işlemler |
| **3a. Karşı-Olgusal Doğrulanmış Doğru Redler** | `0` | İleri fiyat yoluyla zarar edeceği kanıtlanmış redler |
| **3b. Doğrulanmamış Filtre Redleri (Örneklem)** | `962` | Karşı-olgusal testi yapılmamış filtre/seans vetoları (başarı sayılmaz) |
| **4. Doğrulanmamış Potansiyel Aday Vetoları** | `38` | Eğim / Volatilite / Hız / Makro filtresine takılan barlar |
| **5. Açık OHLC Gölge Pozisyonlar** | `0` | Şu an izlenen açık simülasyon kayıtları |
| **Simülasyon Kazanma Oranı (Win Rate)** | `%48.3` | Pozitif Net R kapanış oranı (OHLC modeli) |
| **Kümülatif Simülasyon Brüt R** | `+20.81R` | Maliyet proxy'si öncesi toplam R |
| **Kümülatif Simülasyon Net R** | `-0.39R` | Sabit spread/komisyon/slipaj proxy'si sonrası toplam R |
| **Kümülatif Simülasyon Net PnL** | `+710.83 USD` | Sanal birim bazlı simülasyon getirisi |

## 2. Tarihsel Atıf ve Nedensellik Denetimi (`historical_attribution_audit`)

| Denetim Kalemi | Adet | Not |
| :--- | :---: | :--- |
| **Tam Atıflı (Schema v3) İşlemler** | `0` | Benzersiz `strategy_id` ve `config_hash` içeren kayıtlar |
| **Eksik Atıflı Eski (Legacy v1/v2) İşlemler** | `172` | Bilinmeyen alanları tahmin edilmeden `null` bırakılan eski kayıtlar |
| **Nedensel Makro Eşleşen İşlemler** | `107` | Karar anında `macro_timestamp <= decision_timestamp` şartını sağlayanlar |
| **Makro Verisi Olmayan (`NO_DATA`) Eski İşlemler** | `65` | Makro arşivinden önce gerçekleştiği için gelecekten veri atanmayanlar |
| **Eksik Kimlikli Eski Veto Satırları** | `87845` | Eski log formatından kalan `strategy_id=null` satırlar |

## 3. Kapanış (`exit_reason`) ve Filtre Veto (`ENTRY_DECISION`) Dağılımı

| Kapanış / Filtre Nedeni | Tip | Adet |
| :--- | :---: | :---: |
| `stop` | Simülasyon Kapanışı | `59` |
| `time_stop` | Simülasyon Kapanışı | `45` |
| `breakeven_stop` | Simülasyon Kapanışı | `30` |
| `tp2` | Simülasyon Kapanışı | `17` |
| `runner_trail_stop` | Simülasyon Kapanışı | `11` |
| `breakeven_gap_stop` | Simülasyon Kapanışı | `6` |
| `gap_stop` | Simülasyon Kapanışı | `2` |
| `weekend_close` | Simülasyon Kapanışı | `2` |
| `SESSION_CLOSED` | Filtre Vetosu (Doğrulanmamış) | `36574` |
| `STRATEGY_MODE_VETO` | Filtre Vetosu (Doğrulanmamış) | `31339` |
| `SETUP_NOT_TRIGGERED` | Filtre Vetosu (Doğrulanmamış) | `7065` |
| `TRENDING_SLOPE_VETO` | Filtre Vetosu (Doğrulanmamış) | `3865` |
| `RANDOM_WALK_VETO` | Filtre Vetosu (Doğrulanmamış) | `2399` |
| `YZ_VOL_NOT_EXPANDING` | Filtre Vetosu (Doğrulanmamış) | `2299` |
| `OU_HALFLIFE_OUT_OF_BOUNDS` | Filtre Vetosu (Doğrulanmamış) | `2035` |
| `HIGH_COST_TO_SL` | Filtre Vetosu (Doğrulanmamış) | `1810` |
| `INSUFFICIENT_VELOCITY` | Filtre Vetosu (Doğrulanmamış) | `419` |
| `HTF_TREND_MISALIGNED` | Filtre Vetosu (Doğrulanmamış) | `38` |
| `MACRO_VETO_LONG` | Filtre Vetosu (Doğrulanmamış) | `2` |

## 4. Negatif/Sıfır Net R Simülasyon Kapanışları (Son 25 Kayıt)

| Çıkış Zamanı | Strategy ID / Sembol (TF) | Yön | Çıkış Nedeni | Brüt R | Net R | Makro Durumu | Teşhis |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `2026-11-26 11:15` | `GBPUSD (M15) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.18R` | `DEFENSIVE_HOLD` | FULL_STOP_LOSS (net_r=-1.18R) |
| `2026-11-27 07:30` | `AUDUSD (M15) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.22R` | `DEFENSIVE_HOLD` | FULL_STOP_LOSS (net_r=-1.22R) |
| `2026-11-27 09:30` | `UK100 (M15) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.18R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.18R) |
| `2026-11-27 14:15` | `SUIUSDT (M15) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.25R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.25R) |
| `2026-11-27 21:00` | `BTCUSDT (H1) [LEGACY]` | `LONG` | `time_stop` | `-0.35R` | `-0.41R` | `LONG_ONLY` | TIME_STOP_STALL (gross_r=-0.35R, net_r=-0.41R) |
| `2026-11-27 21:00` | `BNBUSDT (H1) [LEGACY]` | `LONG` | `time_stop` | `-0.14R` | `-0.24R` | `UNKNOWN` | TIME_STOP_STALL (gross_r=-0.14R, net_r=-0.24R) |
| `2026-11-28 00:15` | `ETHUSDT (M15) [LEGACY]` | `SHORT` | `time_stop` | `+0.14R` | `-0.04R` | `UNKNOWN` | COST_PROXY_DRAG_AT_TIME_STOP (gross_r=+0.14R, net_r=-0.04R) |
| `2026-11-29 18:00` | `DOGEUSDT (H1) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.12R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.12R) |
| `2026-11-29 21:00` | `AVAXUSDT (M15) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.20R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.20R) |
| `2026-12-01 14:15` | `EURUSD (M15) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.22R` | `SHORT_ONLY` | FULL_STOP_LOSS (net_r=-1.22R) |
| `2026-12-01 15:00` | `GBPJPY (M15) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.19R` | `SHORT_ONLY` | FULL_STOP_LOSS (net_r=-1.19R) |
| `2026-12-01 15:30` | `EURJPY (M15) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.14R` | `SHORT_ONLY` | FULL_STOP_LOSS (net_r=-1.14R) |
| `2026-12-02 00:00` | `GBPUSD (M15) [LEGACY]` | `SHORT` | `time_stop` | `-0.00R` | `-0.12R` | `NEUTRAL_RANGE` | COST_PROXY_DRAG_AT_TIME_STOP (gross_r=-0.00R, net_r=-0.12R) |
| `2026-12-02 15:00` | `EURJPY (M15) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.10R` | `SHORT_ONLY` | FULL_STOP_LOSS (net_r=-1.10R) |
| `2026-12-02 16:45` | `XAGUSD (M15) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.18R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.18R) |
| `2026-12-03 13:45` | `BNBUSDT (M15) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.07R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.07R) |
| `2026-12-03 21:00` | `BTCUSDT (H1) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.02R` | `NEUTRAL_RANGE` | FULL_STOP_LOSS (net_r=-1.02R) |
| `2026-12-03 09:00` | `DAX40 (M15) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.07R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.07R) |
| `2026-12-04 08:30` | `AUDJPY (M15) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.11R` | `NEUTRAL_RANGE` | FULL_STOP_LOSS (net_r=-1.11R) |
| `2026-12-04 13:00` | `BTCUSDT (H1) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.03R` | `NEUTRAL_RANGE` | FULL_STOP_LOSS (net_r=-1.03R) |
| `2026-12-04 21:30` | `GBPUSD (M15) [LEGACY]` | `LONG` | `weekend_close` | `-0.63R` | `-0.72R` | `SHORT_ONLY` | NON_POSITIVE_CLOSE (exit=weekend_close, net_r=-0.72R) |
| `2026-12-05 17:15` | `BNBUSDT (M15) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.06R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.06R) |
| `2026-12-07 11:00` | `XAUUSD (H1) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.02R` | `NEUTRAL_RANGE` | FULL_STOP_LOSS (net_r=-1.02R) |
| `2026-12-07 12:00` | `XAGUSD (H1) [LEGACY]` | `LONG` | `stop` | `-1.00R` | `-1.09R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.09R) |
| `2026-12-08 17:30` | `AVAXUSDT (M15) [LEGACY]` | `SHORT` | `stop` | `-1.00R` | `-1.22R` | `UNKNOWN` | FULL_STOP_LOSS (net_r=-1.22R) |

## 5. Pozitif Net R Simülasyon Kapanışları (Son 25 Kayıt)

| Çıkış Zamanı | Strategy ID / Sembol (TF) | Yön | Çıkış Nedeni | Brüt R | Net R | Makro Durumu |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `2026-11-26 14:45` | `EURUSD (M15) [LEGACY]` | `LONG` | `breakeven_stop` | `+0.58R` | `+0.41R` | `DEFENSIVE_HOLD` |
| `2026-11-26 14:45` | `EURJPY (M15) [LEGACY]` | `LONG` | `breakeven_stop` | `+0.65R` | `+0.53R` | `DEFENSIVE_HOLD` |
| `2026-11-27 11:30` | `AUDUSD (M15) [LEGACY]` | `LONG` | `breakeven_stop` | `+0.60R` | `+0.40R` | `DEFENSIVE_HOLD` |
| `2026-11-27 22:00` | `XRPUSDT (M15) [LEGACY]` | `SHORT` | `time_stop` | `+0.49R` | `+0.39R` | `UNKNOWN` |
| `2026-11-29 20:15` | `ETHUSDT (M15) [LEGACY]` | `LONG` | `breakeven_stop` | `+0.50R` | `+0.24R` | `UNKNOWN` |
| `2026-12-01 10:15` | `GBPJPY (M15) [LEGACY]` | `LONG` | `breakeven_stop` | `+0.50R` | `+0.27R` | `NEUTRAL_RANGE` |
| `2026-12-01 13:00` | `GBPJPY (M15) [LEGACY]` | `LONG` | `breakeven_stop` | `+0.50R` | `+0.32R` | `SHORT_ONLY` |
| `2026-12-02 00:00` | `USDCHF (M15) [LEGACY]` | `LONG` | `time_stop` | `+0.31R` | `+0.20R` | `SHORT_ONLY` |
| `2026-12-02 02:15` | `LINKUSDT (M15) [LEGACY]` | `SHORT` | `runner_trail_stop` | `+1.71R` | `+1.56R` | `UNKNOWN` |
| `2026-12-02 13:45` | `USDJPY (M15) [LEGACY]` | `LONG` | `runner_trail_stop` | `+2.04R` | `+1.90R` | `LONG_ONLY` |
| `2026-12-03 00:45` | `EURJPY (M15) [LEGACY]` | `SHORT` | `time_stop` | `+0.40R` | `+0.30R` | `SHORT_ONLY` |
| `2026-12-03 10:30` | `XAUUSD (M15) [LEGACY]` | `SHORT` | `tp2` | `+1.57R` | `+1.53R` | `NEUTRAL_RANGE` |
| `2026-12-03 12:15` | `ETHUSDT (M15) [LEGACY]` | `SHORT` | `breakeven_stop` | `+0.50R` | `+0.37R` | `UNKNOWN` |
| `2026-12-03 13:00` | `SOLUSDT (M15) [LEGACY]` | `SHORT` | `runner_trail_stop` | `+1.77R` | `+1.58R` | `NEUTRAL_RANGE` |
| `2026-12-03 18:00` | `CADCHF (H1) [LEGACY]` | `LONG` | `tp2` | `+1.58R` | `+1.40R` | `SHORT_ONLY` |
| `2026-12-04 00:00` | `GBPCHF (H1) [LEGACY]` | `LONG` | `breakeven_gap_stop` | `+0.30R` | `+0.16R` | `SHORT_ONLY` |
| `2026-12-04 03:00` | `EURAUD (H1) [LEGACY]` | `SHORT` | `time_stop` | `+1.24R` | `+1.16R` | `SHORT_ONLY` |
| `2026-12-04 10:45` | `EURAUD (M15) [LEGACY]` | `LONG` | `breakeven_stop` | `+0.74R` | `+0.63R` | `SHORT_ONLY` |
| `2026-12-04 13:30` | `GBPCHF (M15) [LEGACY]` | `LONG` | `breakeven_stop` | `+0.83R` | `+0.61R` | `SHORT_ONLY` |
| `2026-12-04 20:15` | `GBPCHF (M15) [LEGACY]` | `LONG` | `time_stop` | `+0.43R` | `+0.23R` | `SHORT_ONLY` |
| `2026-12-05 14:00` | `ADAUSDT (M15) [LEGACY]` | `SHORT` | `runner_trail_stop` | `+1.25R` | `+1.16R` | `UNKNOWN` |
| `2026-12-05 16:45` | `DOGEUSDT (M15) [LEGACY]` | `SHORT` | `breakeven_stop` | `+0.70R` | `+0.63R` | `UNKNOWN` |
| `2026-12-06 23:00` | `USDCAD (H1) [LEGACY]` | `LONG` | `time_stop` | `+0.46R` | `+0.40R` | `LONG_ONLY` |
| `2026-12-07 05:00` | `GBPUSD (H1) [LEGACY]` | `SHORT` | `time_stop` | `+0.22R` | `+0.14R` | `SHORT_ONLY` |
| `2026-12-08 19:00` | `US30 (M15) [LEGACY]` | `LONG` | `time_stop` | `+1.48R` | `+1.43R` | `LONG_ONLY` |

## 7. Filtreye Takılan Aday Barlar (Karşı-Olgusal Doğrulanmamış — Son 20 Kayıt)

| Bar Zamanı | Sembol (TF) | Strateji Modu | Veto Nedeni | Nedensel Makro Durumu |
| :--- | :---: | :---: | :--- | :---: |
| `2026-12-09 06:00` | **USDJPY** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NO_TRADE` |
| `2026-12-09 06:00` | **AUDUSD** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NO_TRADE` |
| `2026-12-09 06:00` | **CADCHF** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NO_TRADE` |
| `2026-12-09 06:00` | **EURJPY** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NO_TRADE` |
| `2026-12-09 06:00` | **GBPJPY** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NO_TRADE` |
| `2026-12-09 06:00` | **AUDJPY** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NO_TRADE` |
| `2026-12-09 06:00` | **EURAUD** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NO_TRADE` |
| `2026-12-09 06:00` | **GBPCHF** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NO_TRADE` |
| `2026-12-09 06:00` | **XAUUSD** (`H1`) | `MOM_ONLY` | `YZ_VOL_NOT_EXPANDING` | `NO_TRADE` |
| `2026-12-09 06:00` | **XAGUSD** (`H1`) | `MOM_ONLY` | `YZ_VOL_NOT_EXPANDING` | `UNKNOWN` |
| `2026-12-09 06:45` | **NAS100** (`M15`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `LONG_ONLY` |
| `2026-12-09 07:00` | **USDJPY** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NEUTRAL_RANGE` |
| `2026-12-09 07:00` | **CADCHF** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-12-09 07:00` | **EURJPY** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-12-09 07:00` | **GBPJPY** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-12-09 07:00` | **AUDJPY** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-12-09 07:00` | **EURAUD** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `NEUTRAL_RANGE` |
| `2026-12-09 07:00` | **GBPCHF** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `SHORT_ONLY` |
| `2026-12-09 07:00` | **XAGUSD** (`H1`) | `MOM_ONLY` | `INSUFFICIENT_VELOCITY` | `UNKNOWN` |
| `2026-12-09 07:00` | **LINKUSDT** (`H1`) | `OU_ONLY` | `TRENDING_SLOPE_VETO` | `UNKNOWN` |
