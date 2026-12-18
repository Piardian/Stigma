# Phase 2B — FX H1 OU Basket Train & Validation Değerlendirme Raporu (`phase2b_fx_train_validation.md`)

- **Config Hash (`configs/research.json`):** `59e7cb6361e029d33ab497c4d761ee98f0e71a4d45b181732af691af48e4cf7a`
- **Ön-Kayıt Protokolü:** `reports/phase2b_fx_preregistration.md` (`946EE26662E76D77BC424CF2D70C1C90DFFD98B8C015F08D9DB2C9FADACB6B33`)
- **OOS Koruma Durumu:** `oos_bars_loaded = False` (Her paritenin son %20 OOS penceresi belleğe yüklenmeden yalnızca ilk %80 Train+Validation verisi değerlendirilmiştir).
- **Güven Aralığı Yöntemi:** Politis & Romano (1994) Stationary Block Bootstrap (`B=10,000`, `seed=20261209`, beklenen blok uzunluğu $L = \max(3, \lceil n^{1/3} \rceil)$).

## 1. 14 Hipotezin Ayrı Train (%60) ve Validation (%20) Seçim Tablosu (`1.0x` Baz Maliyet)

| # | Parite | Kol (`macro_mode`) | Train İşlem | Train E[R] | Train Net R | Train PF | Val İşlem | Val E[R] | Val Net R | Val PF | Val MaxDD (R) | Seçim Kapısı Kararı (`select_walk_forward_candidate`) |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **H01** | EURUSD | `Autonomous` | 26 | `+0.172` | `+4.48` | `1.49` | 9 | `-0.354` | `-3.19` | `0.36` | `4.00` | **`REJECTED`** (NON_POSITIVE_VAL_PNL(-3.1861), LOW_VAL_PF(0.362<1.050)) |
| **H02** | EURUSD | `EMA200_Direction` | 10 | `-0.016` | `-0.16` | `0.96` | 3 | `-0.342` | `-1.03` | `0.34` | `1.06` | **`INCONCLUSIVE`** (INSUFFICIENT_VAL_TRADES(3<4)) |
| **H03** | GBPUSD | `Autonomous` | 29 | `+0.047` | `+1.36` | `1.11` | 6 | `-0.004` | `-0.03` | `0.99` | `2.80` | **`REJECTED`** (NON_POSITIVE_VAL_PNL(-0.0253), LOW_VAL_PF(0.992<1.050)) |
| **H04** | GBPUSD | `EMA200_Direction` | 15 | `+0.036` | `+0.54` | `1.08` | 1 | `-1.088` | `-1.09` | `0.00` | `1.09` | **`INCONCLUSIVE`** (INSUFFICIENT_VAL_TRADES(1<4)) |
| **H05** | USDJPY | `Autonomous` | 24 | `+0.475` | `+11.40` | `3.58` | 1 | `+0.524` | `+0.52` | `inf` | `0.00` | **`INCONCLUSIVE`** (INSUFFICIENT_VAL_TRADES(1<4)) |
| **H06** | USDJPY | `EMA200_Direction` | 16 | `+0.417` | `+6.68` | `3.48` | 1 | `+0.524` | `+0.52` | `inf` | `0.00` | **`INCONCLUSIVE`** (INSUFFICIENT_VAL_TRADES(1<4)) |
| **H07** | AUDUSD | `Autonomous` | 22 | `+0.039` | `+0.85` | `1.12` | 3 | `+0.031` | `+0.09` | `1.11` | `0.82` | **`INCONCLUSIVE`** (INSUFFICIENT_VAL_TRADES(3<4)) |
| **H08** | AUDUSD | `EMA200_Direction` | 12 | `+0.263` | `+3.15` | `2.98` | 3 | `+0.031` | `+0.09` | `1.11` | `0.82` | **`INCONCLUSIVE`** (INSUFFICIENT_VAL_TRADES(3<4)) |
| **H09** | NZDUSD | `Autonomous` | 21 | `+0.157` | `+3.30` | `1.48` | 5 | `-0.226` | `-1.13` | `0.36` | `1.39` | **`REJECTED`** (NON_POSITIVE_VAL_PNL(-1.1320), LOW_VAL_PF(0.356<1.050)) |
| **H10** | NZDUSD | `EMA200_Direction` | 13 | `+0.246` | `+3.20` | `1.99` | 3 | `-0.113` | `-0.34` | `0.49` | `0.37` | **`INCONCLUSIVE`** (INSUFFICIENT_VAL_TRADES(3<4)) |
| **H11** | USDCAD | `Autonomous` | 26 | `+0.238` | `+6.20` | `1.73` | 9 | `-0.222` | `-2.00` | `0.43` | `2.00` | **`REJECTED`** (NON_POSITIVE_VAL_PNL(-1.9998), LOW_VAL_PF(0.431<1.050)) |
| **H12** | USDCAD | `EMA200_Direction` | 12 | `+0.284` | `+3.40` | `2.02` | 7 | `-0.191` | `-1.34` | `0.44` | `1.82` | **`REJECTED`** (NON_POSITIVE_VAL_PNL(-1.3367), LOW_VAL_PF(0.445<1.050)) |
| **H13** | USDCHF | `Autonomous` | 27 | `-0.143` | `-3.86` | `0.65` | 6 | `-0.252` | `-1.51` | `0.55` | `2.56` | **`REJECTED`** (NON_POSITIVE_TRAIN_PNL(-3.8566), LOW_TRAIN_PF(0.646<1.050), NON_POSITIVE_VAL_PNL(-1.5134), LOW_VAL_PF(0.549<1.050)) |
| **H14** | USDCHF | `EMA200_Direction` | 17 | `-0.386` | `-6.55` | `0.31` | 3 | `-0.622` | `-1.87` | `0.16` | `2.23` | **`INCONCLUSIVE`** (INSUFFICIENT_VAL_TRADES(3<4)) |

## 2. Birleşik Train+Validation (%80) İstatistiksel Metrikler, Stationary Block Bootstrap %95 CI ve 14-Hipotez Holm Tanısı (`1.0x`)

> **Not:** Aşağıdaki birleşik Train+Validation (%80) tablosu seçim için değil, tam istatistiksel metrik setini (Win Rate, Avg Win/Loss, MaxDD, Sharpe, Stationary Block Bootstrap %95 CI ve $M=14$ Holm düzeltmesi) 14 hipotezin tamamı için eksiksiz göstermek amacıyla sunulmuştur.

| # | Hipotez | İşlem | Net E[R] | Brüt E[R] | PF | Win % | Avg Win (R) | Avg Loss (R) | MaxDD (R) | Yıllık Sharpe | Block-Boot %95 CI | Ham $p$ ($E[R]>0$) | Holm $p_{\text{Holm}}$ ($M=14$) | BH $q$ |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|
| **H01** | `EURUSD_H1_OU_ONLY_Autonomous` | 35 | `+0.037` | `+0.121` | `1.09` | %54.3 | `+0.81` | `-0.88` | `4.00` | `+0.13` | `[-0.242, +0.339]` | `0.4199` | **`1.0000`** | `0.5878` |
| **H02** | `EURUSD_H1_OU_ONLY_EMA200_Direction` | 13 | `-0.091` | `-0.016` | `0.78` | %53.8 | `+0.58` | `-0.88` | `2.33` | `-0.22` | `[-0.389, +0.227]` | `0.7131` | **`1.0000`** | `0.8320` |
| **H03** | `GBPUSD_H1_OU_ONLY_Autonomous` | 35 | `+0.038` | `+0.130` | `1.08` | %51.4 | `+0.97` | `-0.95` | `4.82` | `+0.12` | `[-0.230, +0.309]` | `0.3903` | **`1.0000`** | `0.5878` |
| **H04** | `GBPUSD_H1_OU_ONLY_EMA200_Direction` | 16 | `-0.034` | `+0.061` | `0.93` | %50.0 | `+0.93` | `-0.99` | `3.02` | `-0.08` | `[-0.420, +0.356]` | `0.5702` | **`1.0000`** | `0.7258` |
| **H05** | `USDJPY_H1_OU_ONLY_Autonomous` | 25 | `+0.477` | `+0.534` | `3.70` | %76.0 | `+0.86` | `-0.74` | `2.03` | `+1.52` | `[+0.167, +0.779]` | `0.0006` | **`0.0084`** | `0.0084` |
| **H06** | `USDJPY_H1_OU_ONLY_EMA200_Direction` | 17 | `+0.424` | `+0.484` | `3.68` | %82.4 | `+0.71` | `-0.90` | `1.09` | `+1.27` | `[+0.114, +0.753]` | `0.0044` | **`0.0572`** | `0.0308` |
| **H07** | `AUDUSD_H1_OU_ONLY_Autonomous` | 25 | `+0.038` | `+0.142` | `1.12` | %52.0 | `+0.70` | `-0.68` | `4.34` | `+0.14` | `[-0.243, +0.329]` | `0.4058` | **`1.0000`** | `0.5878` |
| **H08** | `AUDUSD_H1_OU_ONLY_EMA200_Direction` | 15 | `+0.216` | `+0.327` | `2.35` | %66.7 | `+0.57` | `-0.48` | `1.27` | `+0.87` | `[-0.051, +0.506]` | `0.0617` | **`0.7403`** | `0.2879` |
| **H09** | `NZDUSD_H1_OU_ONLY_Autonomous` | 26 | `+0.083` | `+0.212` | `1.25` | %57.7 | `+0.72` | `-0.78` | `2.88` | `+0.28` | `[-0.180, +0.347]` | `0.2720` | **`1.0000`** | `0.5439` |
| **H10** | `NZDUSD_H1_OU_ONLY_EMA200_Direction` | 16 | `+0.179` | `+0.318` | `1.74` | %62.5 | `+0.68` | `-0.65` | `1.79` | `+0.55` | `[-0.196, +0.589]` | `0.1985` | **`1.0000`** | `0.5439` |
| **H11** | `USDCAD_H1_OU_ONLY_Autonomous` | 35 | `+0.120` | `+0.220` | `1.35` | %60.0 | `+0.77` | `-0.86` | `4.96` | `+0.43` | `[-0.232, +0.452]` | `0.2630` | **`1.0000`** | `0.5439` |
| **H12** | `USDCAD_H1_OU_ONLY_EMA200_Direction` | 19 | `+0.109` | `+0.209` | `1.36` | %68.4 | `+0.60` | `-0.95` | `2.41` | `+0.30` | `[-0.196, +0.438]` | `0.2518` | **`1.0000`** | `0.5439` |
| **H13** | `USDCHF_H1_OU_ONLY_Autonomous` | 33 | `-0.163` | `-0.055` | `0.62` | %54.5 | `+0.49` | `-0.95` | `6.76` | `-0.68` | `[-0.344, +0.021]` | `0.9579` | **`1.0000`** | `0.9980` |
| **H14** | `USDCHF_H1_OU_ONLY_EMA200_Direction` | 20 | `-0.421` | `-0.307` | `0.28` | %40.0 | `+0.41` | `-0.98` | `8.42` | `-1.52` | `[-0.712, -0.119]` | `0.9980` | **`1.0000`** | `0.9980` |

## 3. Yıllık Performans Dağılımı (Train+Validation %80, `1.0x` Net E[R] ve İşlem Sayısı)

| # | Hipotez | 2023 (n / E[R]) | 2024 (n / E[R]) | 2025 (n / E[R]) | 2026-Şub'a Kadar (n / E[R]) |
|---|---|---|---|---|---|
| **H01** | `EURUSD_H1_OU_ONLY_Autonomous` | 11 / `-0.218R` (`-2.40R`) | 13 / `+0.349R` (`+4.54R`) | 10 / `-0.037R` (`-0.37R`) | 1 / `-0.479R` (`-0.48R`) |
| **H02** | `EURUSD_H1_OU_ONLY_EMA200_Direction` | 7 / `-0.263R` (`-1.84R`) | 3 / `+0.559R` (`+1.68R`) | 2 / `-0.273R` (`-0.55R`) | 1 / `-0.479R` (`-0.48R`) |
| **H03** | `GBPUSD_H1_OU_ONLY_Autonomous` | 13 / `+0.108R` (`+1.40R`) | 13 / `+0.070R` (`+0.92R`) | 8 / `-0.307R` (`-2.46R`) | 1 / `+1.482R` (`+1.48R`) |
| **H04** | `GBPUSD_H1_OU_ONLY_EMA200_Direction` | 6 / `+0.201R` (`+1.21R`) | 8 / `+0.050R` (`+0.40R`) | 2 / `-1.079R` (`-2.16R`) | 0 / — |
| **H05** | `USDJPY_H1_OU_ONLY_Autonomous` | 11 / `+0.447R` (`+4.91R`) | 11 / `+0.313R` (`+3.45R`) | 2 / `+1.520R` (`+3.04R`) | 1 / `+0.524R` (`+0.52R`) |
| **H06** | `USDJPY_H1_OU_ONLY_EMA200_Direction` | 6 / `+0.198R` (`+1.19R`) | 8 / `+0.306R` (`+2.45R`) | 2 / `+1.520R` (`+3.04R`) | 1 / `+0.524R` (`+0.52R`) |
| **H07** | `AUDUSD_H1_OU_ONLY_Autonomous` | 11 / `+0.111R` (`+1.22R`) | 8 / `-0.212R` (`-1.69R`) | 6 / `+0.237R` (`+1.42R`) | 0 / — |
| **H08** | `AUDUSD_H1_OU_ONLY_EMA200_Direction` | 3 / `+0.758R` (`+2.27R`) | 6 / `+0.091R` (`+0.55R`) | 6 / `+0.071R` (`+0.43R`) | 0 / — |
| **H09** | `NZDUSD_H1_OU_ONLY_Autonomous` | 8 / `-0.157R` (`-1.25R`) | 11 / `+0.256R` (`+2.82R`) | 7 / `+0.086R` (`+0.60R`) | 0 / — |
| **H10** | `NZDUSD_H1_OU_ONLY_EMA200_Direction` | 5 / `-0.115R` (`-0.58R`) | 8 / `+0.472R` (`+3.78R`) | 3 / `-0.113R` (`-0.34R`) | 0 / — |
| **H11** | `USDCAD_H1_OU_ONLY_Autonomous` | 9 / `+0.533R` (`+4.80R`) | 16 / `+0.155R` (`+2.47R`) | 9 / `-0.318R` (`-2.86R`) | 1 / `-0.211R` (`-0.21R`) |
| **H12** | `USDCAD_H1_OU_ONLY_EMA200_Direction` | 5 / `+0.448R` (`+2.24R`) | 6 / `+0.373R` (`+2.24R`) | 7 / `-0.314R` (`-2.20R`) | 1 / `-0.211R` (`-0.21R`) |
| **H13** | `USDCHF_H1_OU_ONLY_Autonomous` | 13 / `-0.291R` (`-3.79R`) | 13 / `+0.076R` (`+0.99R`) | 6 / `-0.544R` (`-3.26R`) | 1 / `+0.686R` (`+0.69R`) |
| **H14** | `USDCHF_H1_OU_ONLY_EMA200_Direction` | 8 / `-0.666R` (`-5.33R`) | 8 / `-0.020R` (`-0.16R`) | 4 / `-0.732R` (`-2.93R`) | 0 / — |

## 4. Volatilite Rejimi ve Yön (LONG / SHORT) Bazlı Performans (`1.0x`, Train+Validation %80)

| # | Hipotez | Düşük Vol (n / E[R]) | Orta Vol (n / E[R]) | Yüksek Vol (n / E[R]) | LONG (n / E[R]) | SHORT (n / E[R]) |
|---|---|---|---|---|---|---|
| **H01** | `EURUSD_H1_OU_ONLY_Autonomous` | 12 / `-0.212R` | 11 / `+0.319R` | 12 / `+0.027R` | 18 / `-0.154R` | 17 / `+0.239R` |
| **H02** | `EURUSD_H1_OU_ONLY_EMA200_Direction` | 5 / `-0.159R` | 4 / `-0.256R` | 4 / `+0.159R` | 8 / `-0.244R` | 5 / `+0.153R` |
| **H03** | `GBPUSD_H1_OU_ONLY_Autonomous` | 12 / `+0.265R` | 11 / `-0.065R` | 12 / `-0.095R` | 24 / `-0.107R` | 11 / `+0.356R` |
| **H04** | `GBPUSD_H1_OU_ONLY_EMA200_Direction` | 6 / `+0.221R` | 5 / `-0.096R` | 5 / `-0.279R` | 13 / `-0.089R` | 3 / `+0.201R` |
| **H05** | `USDJPY_H1_OU_ONLY_Autonomous` | 9 / `+0.050R` | 8 / `+0.935R` | 8 / `+0.500R` | 19 / `+0.556R` | 6 / `+0.225R` |
| **H06** | `USDJPY_H1_OU_ONLY_EMA200_Direction` | 6 / `-0.127R` | 5 / `+0.906R` | 6 / `+0.571R` | 16 / `+0.417R` | 1 / `+0.524R` |
| **H07** | `AUDUSD_H1_OU_ONLY_Autonomous` | 9 / `-0.280R` | 8 / `+0.170R` | 8 / `+0.262R` | 10 / `+0.406R` | 15 / `-0.208R` |
| **H08** | `AUDUSD_H1_OU_ONLY_EMA200_Direction` | 5 / `-0.238R` | 5 / `+0.441R` | 5 / `+0.446R` | 6 / `+0.406R` | 9 / `+0.090R` |
| **H09** | `NZDUSD_H1_OU_ONLY_Autonomous` | 9 / `+0.079R` | 8 / `+0.321R` | 9 / `-0.124R` | 11 / `+0.265R` | 15 / `-0.050R` |
| **H10** | `NZDUSD_H1_OU_ONLY_EMA200_Direction` | 6 / `+0.317R` | 5 / `+0.229R` | 5 / `-0.037R` | 6 / `+0.473R` | 10 / `+0.003R` |
| **H11** | `USDCAD_H1_OU_ONLY_Autonomous` | 12 / `-0.169R` | 11 / `+0.596R` | 12 / `-0.027R` | 15 / `-0.138R` | 20 / `+0.314R` |
| **H12** | `USDCAD_H1_OU_ONLY_EMA200_Direction` | 7 / `-0.161R` | 6 / `+0.660R` | 6 / `-0.128R` | 7 / `+0.014R` | 12 / `+0.164R` |
| **H13** | `USDCHF_H1_OU_ONLY_Autonomous` | 11 / `-0.330R` | 11 / `-0.236R` | 11 / `+0.077R` | 18 / `-0.027R` | 15 / `-0.326R` |
| **H14** | `USDCHF_H1_OU_ONLY_EMA200_Direction` | 7 / `-0.090R` | 6 / `-0.450R` | 7 / `-0.727R` | 11 / `-0.137R` | 9 / `-0.769R` |

## 5. Temel Bulgular (Train & Validation)

1. **Hiçbir Hipotez (`0 / 14`) Train + Validation Seçim Kapısını Geçemedi:**
   - **6 hipotez (`H01 EURUSD Auto`, `H03 GBPUSD Auto`, `H09 NZDUSD Auto`, `H11 USDCAD Auto`, `H12 USDCAD EMA200`, `H13 USDCHF Auto`)** yeterli örneklem büyüklüğüne ulaştığı halde (`train >= 10` ve `val >= 4` işlem) Validation döneminde **negatif net R** (`-0.03R` ila `-3.19R`) üreterek **`REJECTED` (`FAILED`)** oldu. Özellikle 2023–2024 Train döneminde pozitif görünen `EURUSD Auto` (`+4.48R`), `NZDUSD Auto` (`+3.30R`), `USDCAD Auto` (`+6.20R`) ve `USDCAD EMA200` (`+3.40R`) kollarının tamamı 2025–Şubat 2026 Validation döneminde negatife döndü.
   - **8 hipotez (`H02`, `H04`, `H05`, `H06`, `H07`, `H08`, `H10`, `H14`)** ~9.5 aylık Validation penceresinde (4,950 H1 bar) yalnızca **1 ila 3 işlem** üretebildi (`min_val_trades = 4` şartının altında) ve kural gereği **`INCONCLUSIVE`** olarak bırakıldı.
2. **Çoklu Test (Holm $M=14$) Etkisi:** 14 hipotezlik ailede birleşik Train+Validation (%80) verisinde yalnızca `H05 USDJPY H1 Autonomous` tanısal olarak $p_{\text{Holm}} = 0.0084$ gösterse de bu parite hem daha önceki Phase 5 ve Phase 2A çalışmalarında incelenmiş (yeni bağımsız keşif değil) hem de 9.5 aylık Validation penceresinde yalnızca **1 işlem** üretebildiği için seçim kapısını geçememiş (`INCONCLUSIVE`, $p_{\text{Holm, OOS}} = 1.0000$) ve diğer 13 hipotezin tamamında tanısal Train+Val $p_{\text{Holm}} \ge 0.0572$ kalmıştır.
