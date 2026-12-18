# Phase 2B — FX H1 OU Basket Nihai Karar Raporu (`phase2b_fx_final_decision.md`)

## Nihai Karar Özeti

- **`CONFIRMED_POSITIVE_EDGE: NONE`**
- **Config Hash:** `59e7cb6361e029d33ab497c4d761ee98f0e71a4d45b181732af691af48e4cf7a`
- **FAILED:** `6` / 14
- **INCONCLUSIVE:** `8` / 14
- **PROMISING:** `0` / 14
- **POSITIVE_EDGE_CANDIDATE:** `0` / 14
- **CONFIRMED_POSITIVE_EDGE:** `0` / 14

## 1. 14 Hipotezin Tamamını İçeren Ana Performans ve Sınıflandırma Tablosu

| # | Parite | Kol | Train İşlem (`1x`) | Train E[R] (`1x`) | Train PF (`1x`) | Val İşlem (`1x`) | Val E[R] (`1x`) | Val PF (`1x`) | Train+Val %95 Block-CI (`1x`) | `2.0x` Train+Val E[R] | Holm $p_{\text{Holm}}$ (Train+Val / OOS) | OOS Durumu | Nihai Statü |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|---|---|
| **H01** | **EURUSD** | `Autonomous` | 26 | `+0.172` | `1.49` | 9 | `-0.354` | `0.36` | `[-0.242, +0.339]` | `-0.048` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`FAILED`** |
| **H02** | **EURUSD** | `EMA200_Direction` | 10 | `-0.016` | `0.96` | 3 | `-0.342` | `0.34` | `[-0.389, +0.227]` | `-0.166` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`INCONCLUSIVE`** |
| **H03** | **GBPUSD** | `Autonomous` | 29 | `+0.047` | `1.11` | 6 | `-0.004` | `0.99` | `[-0.230, +0.309]` | `-0.054` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`FAILED`** |
| **H04** | **GBPUSD** | `EMA200_Direction` | 15 | `+0.036` | `1.08` | 1 | `-1.088` | `0.00` | `[-0.420, +0.356]` | `-0.129` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`INCONCLUSIVE`** |
| **H05** | **USDJPY** | `Autonomous` | 24 | `+0.475` | `3.58` | 1 | `+0.524` | `inf` | `[+0.167, +0.779]` | `+0.420` | `0.0084` / `1.0000` | Korundu (Geçemedi) | **`INCONCLUSIVE`** |
| **H06** | **USDJPY** | `EMA200_Direction` | 16 | `+0.417` | `3.48` | 1 | `+0.524` | `inf` | `[+0.114, +0.753]` | `+0.363` | `0.0572` / `1.0000` | Korundu (Geçemedi) | **`INCONCLUSIVE`** |
| **H07** | **AUDUSD** | `Autonomous` | 22 | `+0.039` | `1.12` | 3 | `+0.031` | `1.11` | `[-0.243, +0.329]` | `-0.025` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`INCONCLUSIVE`** |
| **H08** | **AUDUSD** | `EMA200_Direction` | 12 | `+0.263` | `2.98` | 3 | `+0.031` | `1.11` | `[-0.051, +0.506]` | `+0.207` | `0.7403` / `1.0000` | Korundu (Geçemedi) | **`INCONCLUSIVE`** |
| **H09** | **NZDUSD** | `Autonomous` | 21 | `+0.157` | `1.48` | 5 | `-0.226` | `0.36` | `[-0.180, +0.347]` | `-0.090` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`FAILED`** |
| **H10** | **NZDUSD** | `EMA200_Direction` | 13 | `+0.246` | `1.99` | 3 | `-0.113` | `0.49` | `[-0.196, +0.589]` | `-0.021` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`INCONCLUSIVE`** |
| **H11** | **USDCAD** | `Autonomous` | 26 | `+0.238` | `1.73` | 9 | `-0.222` | `0.43` | `[-0.232, +0.452]` | `+0.036` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`FAILED`** |
| **H12** | **USDCAD** | `EMA200_Direction` | 12 | `+0.284` | `2.02` | 7 | `-0.191` | `0.44` | `[-0.196, +0.438]` | `+0.008` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`FAILED`** |
| **H13** | **USDCHF** | `Autonomous` | 27 | `-0.143` | `0.65` | 6 | `-0.252` | `0.55` | `[-0.344, +0.021]` | `-0.306` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`FAILED`** |
| **H14** | **USDCHF** | `EMA200_Direction` | 17 | `-0.386` | `0.31` | 3 | `-0.622` | `0.16` | `[-0.712, -0.119]` | `-0.625` | `1.0000` / `1.0000` | Korundu (Geçemedi) | **`INCONCLUSIVE`** |

## 2. Yapısal Teşhis: Stigma H1 OU Motoru Neden Pozitif Edge Kanıtlayamadı?

1. **Validation Döneminde Rejim Kırılması (`FAILED` Olan 6 Hipotez):**
   - `EURUSD Autonomous` (`H01`), `GBPUSD Autonomous` (`H03`), `NZDUSD Autonomous` (`H09`), `USDCAD Autonomous` (`H11`) ve `USDCAD EMA200_Direction` (`H12`) kolları 2023–Mayıs 2025 Train döneminde pozitif net R ürettiği halde, Mayıs 2025–Şubat 2026 Validation döneminde topluca negatif expectancy üretmiştir (`USDCHF Autonomous` ise hem Train hem Validation'da negatiftir).
   - Yıllık kırılım tablosu (`phase2b_fx_train_validation.md` Bölüm 3), OU mean-reversion kurallarının 2023–2024 dar bant dönemlerinde sınırlı kâr üretirken 2025–2026 yönlü makro/kur hareketlerinde stop-loss serilerine yakalandığını göstermektedir.
2. **Aşırı Sıkı Kapı Kesişimi ve Yetersiz Sinyal Frekansı (`INCONCLUSIVE` Olan 8 Hipotez):**
   - H1 zaman diliminde eşzamanlı Hurst (`<0.47` veya `<0.50 & VR<0.90`), AR(1) `phi < -0.02`, yarı-ömür `[2, 40]`, Kalman hız filtresi (`<= 0.12 ATR`), Z-skoru (`>= 2.20` + dönüş mumu `0.60` kantili), aktif seans (`06:00-20:00 UTC`) ve `EMA200_Direction` filtrelerinin kesişimi **4 yıllık (~24,750 H1 bar) verinin %80'inde parite başına yalnızca 13 ila 35 işlem** (yılda ortalama 4–10 işlem) üretmektedir.
   - ~9.5 aylık Validation penceresinde 8 hipotez yalnızca **1 ila 3 işlem** üretebildiği için istatistiksel güç sıfıra yakındır.
3. **Çoklu Test Düzeltmesi (`M = 14` Holm) ve Block Bootstrap Gerçeği:**
   - Kilitli OOS ailesi üzerinde ($M = 14$) hiçbir hipotez OOS kapısına ulaşamadığı için tüm 14 hipotezin OOS Holm düzeltmeli değeri $p_{\text{Holm, OOS}} = 1.0000$'dır (`0 / 14` sonuç ayakta kalmıştır).
   - Tanısal birleşik Train+Validation (%80) verisinde dahi Stigma'da ilk kez test edilen 5 temiz FX paritesinin (`GBPUSD`, `AUDUSD`, `NZDUSD`, `USDCAD`, `USDCHF` — 10 hipotez) hiçbirisi Holm düzeltmesini geçememiştir ($p_{\text{Holm, Train+Val}} \in [0.7403, 1.0000]$). Yalnızca daha önce Phase 5 ve Phase 2A'da incelenmiş olan `H05 USDJPY H1 Autonomous` 2023-2024 Train dönemindeki 24 işlemden ötürü tanısal Train+Val'de $p_{\text{Holm}} = 0.0084$ vermiş, fakat Validation penceresinde tek 1 işlemde kalarak (`1 < 4`) seçim kapısını geçememiştir (`INCONCLUSIVE`).

## 3. Sekiz Zorunlu Soruya Net Yanıtlar

1. **Kaç hipotez `FAILED`?** **6 hipotez** (`H01 EURUSD Autonomous`, `H03 GBPUSD Autonomous`, `H09 NZDUSD Autonomous`, `H11 USDCAD Autonomous`, `H12 USDCAD EMA200_Direction`, `H13 USDCHF Autonomous`).
2. **Kaç hipotez `INCONCLUSIVE`?** **8 hipotez** (`H02 EURUSD EMA200_Direction`, `H04 GBPUSD EMA200_Direction`, `H05 USDJPY Autonomous`, `H06 USDJPY EMA200_Direction`, `H07 AUDUSD Autonomous`, `H08 AUDUSD EMA200_Direction`, `H10 NZDUSD EMA200_Direction`, `H14 USDCHF EMA200_Direction`).
3. **Kaç hipotez `PROMISING`?** **0 hipotez.** (Ayrıca `POSITIVE_EDGE_CANDIDATE`: **0**).
4. **Kaç hipotez temiz OOS'a geçebildi?** **0 hipotez.** Hiçbir kol önceden kilitlenmiş Train/Validation kriterlerini geçemediği için OOS pencereleri açılmamış ve %100 temiz korunmuştur.
5. **Hangi hipotezler `2x` maliyete dayanabildi?** **Hiçbiri (`0 / 14`)** hem Train hem de yeterli örneklemli Validation bölmesinde `2.0x` maliyete dayanamamıştır.
6. **Multiple testing (14-hipotez Holm) düzeltmesinden sonra hangi sonuçlar ayakta kaldı?** **Doğrulama (OOS) aşamasında hiçbir sonuç (`0 / 14`) ayakta kalmadı** ($p_{\text{Holm, OOS}} = 1.0000$, çünkü hiçbir kol Train+Validation seçim kapısını geçemedi). İlk kez test edilen 5 temiz paritenin 10 hipotezinde birleşik Train+Val tanısal $p_{\text{Holm}}$ değerleri de `0.7403 – 1.0000` aralığındadır; yalnızca önceden bilinen `H05 USDJPY H1 Autonomous` Train dönemindeki 24 işlemle tanısal Train+Val'de $p_{\text{Holm}} = 0.0084$ göstermiş ancak Validation'da 1 işlemde kalarak elenmiştir (`INCONCLUSIVE`).
7. **Doğrulanmış pozitif edge bulundu mu?** **Hayır. `CONFIRMED_POSITIVE_EDGE: NONE`**
