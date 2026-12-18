# Phase 2B — FX H1 OU Basket Ön-Kayıt Protokolü (`phase2b_fx_preregistration.md`)

> **KİLİTLEME BEYANI:** Bu deney protokolü, Phase 2B kapsamında **hiçbir backtest çalıştırılmadan ve hiçbir FX H1 performansı görülmeden önce** oluşturulmuş ve SHA-256 özeti alınarak dondurulmuştur. Önceki Phase 2A sonuçları (`NAS100 M15 OU = FAILED`, `BTCUSDT H1 OU = FAILED`, `USDJPY H1 OU = INCONCLUSIVE`, `CONFIRMED_POSITIVE_EDGE = NONE`) değiştirilmemiş ve parite bazlı hiçbir parametre optimizasyonu yapılmamıştır.

- **Kilitli Etkin Konfigürasyon (`configs/research.json`):** `59e7cb6361e029d33ab497c4d761ee98f0e71a4d45b181732af691af48e4cf7a` (`stigma-phase1-v1`)
- **Veri Manifesti:** `reports/phase2b_fx_data_manifest.json` (`data/frozen_phase2b_fx/*.parquet`)
- **Çalışma Dalı / Base Commit:** `phase1/research-integrity-isolation` (base `ededc63870f0ee03e6c2210673384d178079c1b1`)
- **Yürütme Modeli:** `OHLC_BAR_SIMULATION` (bar içi belirsizlikte önce stop-loss kontrol edilir; gerçek broker fill değildir).

---

## 1. Araştırma Evreni ve 14 İzole Hipotez (`StrategyIdentity`)

Timeframe sabit olarak **`H1`** (60 dakika), strateji modu sabit olarak **`OU_ONLY`** (`OU_MEAN_REVERSION`). Her parite için iki bağımsız kol (`Autonomous` ve fiyat türevli dahili `EMA200_Direction`) test edilmektedir. Dış Begonya Macro verisi bu deneye dahil değildir.

| Hipotez # | Parite | TF | Mod | Kol (`macro_mode`) | Kanonik `StrategyIdentity` | Önceki Stigma Kullanımı / Bağımsızlık |
|---:|---|---|---|---|---|---|
| H01 | EURUSD | H1 | OU_ONLY | `Autonomous` | `LOCAL_FROZEN:EURUSD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Önceden İncelenmiş (Phase 5 Matrix) |
| H02 | EURUSD | H1 | OU_ONLY | `EMA200_Direction` | `LOCAL_FROZEN:EURUSD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Önceden İncelenmiş (Phase 5 Matrix) |
| H03 | GBPUSD | H1 | OU_ONLY | `Autonomous` | `LOCAL_FROZEN:GBPUSD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H04 | GBPUSD | H1 | OU_ONLY | `EMA200_Direction` | `LOCAL_FROZEN:GBPUSD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H05 | USDJPY | H1 | OU_ONLY | `Autonomous` | `LOCAL_FROZEN:USDJPY:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Önceden İncelenmiş (Phase 5 + Phase 2A Train/Val) |
| H06 | USDJPY | H1 | OU_ONLY | `EMA200_Direction` | `LOCAL_FROZEN:USDJPY:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Önceden İncelenmiş (Phase 5 + Phase 2A Train/Val) |
| H07 | AUDUSD | H1 | OU_ONLY | `Autonomous` | `LOCAL_FROZEN:AUDUSD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H08 | AUDUSD | H1 | OU_ONLY | `EMA200_Direction` | `LOCAL_FROZEN:AUDUSD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H09 | NZDUSD | H1 | OU_ONLY | `Autonomous` | `LOCAL_FROZEN:NZDUSD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H10 | NZDUSD | H1 | OU_ONLY | `EMA200_Direction` | `LOCAL_FROZEN:NZDUSD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H11 | USDCAD | H1 | OU_ONLY | `Autonomous` | `LOCAL_FROZEN:USDCAD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H12 | USDCAD | H1 | OU_ONLY | `EMA200_Direction` | `LOCAL_FROZEN:USDCAD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H13 | USDCHF | H1 | OU_ONLY | `Autonomous` | `LOCAL_FROZEN:USDCHF:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |
| H14 | USDCHF | H1 | OU_ONLY | `EMA200_Direction` | `LOCAL_FROZEN:USDCHF:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | **Temiz / İlk Kez Test Ediliyor** |

---

## 2. Sabit Strateji Mantığı (Sıfır Parametre Değişikliği)

`configs/research.json` içindeki kilitli parametreler tüm 14 kol için birebir aynıdır:
- **Karar Penceresi:** `window_bars = 350`, `min_bars = 150`, `ou_regression_bars = 120`, `hurst_window = 100`, `hurst_lags = [2, 4, 8, 16]`, `vr_lag = 2`.
- **Random-Walk Veto:** `H in [0.47, 0.53]` ve `VR in [0.95, 1.05]` ise veto.
- **OU Mean-Reversion Rejim ve Giriş Kuralı:**
  - `H < 0.47` veya (`H < 0.50` ve `VR < 0.90`).
  - AR(1) / OU `phi < -0.02` ve yarı-ömür `half_life in [2.0, 40.0]` H1 bar.
  - Kalman hız filtresi `|velocity| <= 0.12 * ATR14` ve 20-bar EMA200 eğimi `<= 2.5 * ATR14`.
  - Z-skoru kurulumu: önceki bar `|z_{t-1}| >= 2.20` veya mevcut bar `|z_t| >= 2.20`, dönüş onayı `|z_t| >= 2.05` + dönüş yönünde mum kapanış kantili (`0.60`).
  - `EMA200_Direction` kolunda ek olarak: yalnızca `Close > EMA200` iken LONG, `Close < EMA200` iken SHORT izni verilir (`Autonomous` kolunda bu yön kısıtı yoktur).
- **Risk, Çıkış ve Dynamic Time-Stop (H1):**
  - Giriş: Sinyal barını izleyen barın açılış fiyatından (`fill_next_open`).
  - Stop-Loss: `1.4 * ATR14`; TP1: `1.15 R` (%50 kapama + kalan %50 Breakeven'a çekilir); TP2: `2.0 R` (tam kapama).
  - H1 Dynamic Time-Stop: `clamp(round(2.0 * half_life), min=6, max=24)` bar; TP1 vurulmuşsa veya yüzen kâr `>= +0.50 R` ise tutma süresi `2x` uzatılır (`extend_hold_multiplier = 2`).
  - SL Cooldown: Tam stop sonrası `4` H1 bar bekleme (`sl_cooldown_bars = 4`).
  - Seans Kuralı: `session_type = "mt5"` (FX aktif giriş saatleri `06:00 <= UTC hour < 20:00`, Cuma akşamı korumasız pozisyon haftasonu kapaması).
  - Ön-Giriş Maliyet Kapısı: `initial_risk >= 3.5 * round_trip_cost` ve maliyet sonrası net TP2 RR `>= 1.6`.

---

## 3. Maliyet Modeli ve Stres Senaryoları (`1.0x`, `1.5x`, `2.0x`)

`phase2b_fx_data_integrity.md` Bölüm 4'te kanıtlandığı üzere yerel parquet dosyalarındaki `spread_price` sütunu barların %39-%95.7'sinde `0.0` olduğundan ve gerçek komisyon/slippage verisi bulunmadığından, maliyetler **kesin ölçülmüş broker verisi olarak sunulmamaktadır**. Bunun yerine Stigma'nın önceden tanımlı parametrik round-trip maliyet tablosu (`COSTS`, fiyat biriminde `spread + commission + slippage`) baz alınmış ve belirsizliği stres altında sınamak üzere `1.0x`, `1.5x` ve `2.0x` çarpanlarıyla hem karar kapısında hem de net R hesabında çalıştırılmıştır:

| Parite | Spread | Komisyon | Slippage | `1.0x` Toplam (Fiyat / Pip) | `1.5x` Toplam (Fiyat / Pip) | `2.0x` Toplam (Fiyat / Pip) |
|---|---:|---:|---:|---|---|---|
| **EURUSD** | 0.00010 | 0.00004 | 0.00002 | `0.00016` (1.6 pip) | `0.00024` (2.4 pip) | `0.00032` (3.2 pip) |
| **GBPUSD** | 0.00014 | 0.00004 | 0.00003 | `0.00021` (2.1 pip) | `0.000315` (3.15 pip) | `0.00042` (4.2 pip) |
| **USDJPY** | 0.012 | 0.005 | 0.003 | `0.020` (2.0 pip) | `0.030` (3.0 pip) | `0.040` (4.0 pip) |
| **AUDUSD** | 0.00012 | 0.00004 | 0.00003 | `0.00019` (1.9 pip) | `0.000285` (2.85 pip) | `0.00038` (3.8 pip) |
| **NZDUSD** | 0.00015 | 0.00004 | 0.00003 | `0.00022` (2.2 pip) | `0.00033` (3.3 pip) | `0.00044` (4.4 pip) |
| **USDCAD** | 0.00012 | 0.00004 | 0.00003 | `0.00019` (1.9 pip) | `0.000285` (2.85 pip) | `0.00038` (3.8 pip) |
| **USDCHF** | 0.00012 | 0.00004 | 0.00003 | `0.00019` (1.9 pip) | `0.000285` (2.85 pip) | `0.00038` (3.8 pip) |

---

## 4. Kronolojik Train / Validation / OOS Koruması

1. **Bölme Oranları (`configs/research.json`):** İlk `%60` Train (~Aralık 2022 – 5 Mayıs 2025), sonraki `%20` Validation (~5 Mayıs 2025 – 19 Şubat 2026), son `%20` Kilitli OOS (~19 Şubat 2026 – 4 Aralık 2026). İşlemler `entry_time` zaman damgasına göre bölmeye atanır.
2. **Aşama 1 — Train/Validation Seçim ve Maliyet Stresi (OOS Yüklenmez):**
   - Her 14 hipotez yalnızca `df.iloc[:i_val]` (ilk %80 veri) üzerinde `1.0x`, `1.5x` ve `2.0x` maliyetlerle çalıştırılır. OOS barları belleğe dahi alınmaz.
   - Aday kilitleme kapısı (`select_walk_forward_candidate`, `1.0x` baz maliyette):
     - `train_trades >= 10` ve `val_trades >= 4` (altındaysa doğrudan **`INCONCLUSIVE`**, OOS'a geçmez).
     - `train_net_pnl > 0`, `train_pf >= 1.05`, `val_net_pnl > 0`, `val_pf >= 1.05`, `val_max_dd_pct < 0.20` (karşılamıyorsa doğrudan **`FAILED`**, OOS'a geçmez).
3. **Aşama 2 — Kilitli Adayların Tek-Geçişli OOS Doğrulaması:**
   - Yalnızca Aşama 1'de `FORWARD_CANDIDATE` olarak kilitlenen hipotezler (`reports/phase2b_locked_candidates.json`) OOS penceresinde (`1.0x`, `1.5x`, `2.0x` maliyetlerle) **yalnızca bir kez** değerlendirilir.
   - OOS'a geçemeyen hipotezlerin OOS verisine dokunulmaz (temiz kalır).

---

## 5. İstatistiksel Çıkarım: Zaman Serisi Block Bootstrap & 14-Hipotez Holm Düzeltmesi

1. **Zaman Serisi Bağımlılığı İçin Stationary / Moving Block Bootstrap (%95 Güven Aralığı ve p-değeri):**
   - Ardışık işlemler arasındaki otokorelasyon ve rejim kümelenmesini dikkate almak amacıyla i.i.d. bootstrap yerine **Politis & Romano (1994) Stationary Block Bootstrap** (geometrik blok uzunluğu dağılımı, beklenen blok uzunluğu $L = \max(3, \lceil n^{1/3} \rceil)$, $B = 10{,}000$ tekrar, sabit tohum `seed = 20261209`) kullanılır.
   - Her bölme ve maliyet senaryosu için Net Expectancy ($\mathbb{E}[R]$) üzerinde `%95` block-bootstrap güven aralığı $[CI_{2.5\%}, CI_{97.5\%}]$ ve tek yönlü $H_0: \mathbb{E}[R] \le 0$ testinin p-değeri hesaplanır.
2. **14 Hipotez Ailesi Üzerinde Çoklu Test Düzeltmesi (Holm-Bonferroni):**
   - Aile büyüklüğü önceden **$M = 14$** olarak sabitlenmiştir (tüm 7 parite × 2 kol).
   - OOS'a geçemeyen (`FAILED` veya `INCONCLUSIVE`) hipotezler elendiği için aile içinde $p = 1.0$ olarak tutulur; OOS'a geçen adayların ham block-bootstrap p-değerleri tüm $M = 14$ aile büyüklüğüne karşı **Holm step-down** ($\alpha = 0.05$) yöntemiyle düzeltilir ($p_{\text{Holm}}$). Ayrıca Benjamini-Hochberg FDR $q$-değeri de raporlanır.

---

## 6. Önceden Sabitlenmiş Sonuç Sınıflandırma Kuralları

Her hipoteze aşağıdaki 5 statüden tam olarak biri atanır:

- **`FAILED`**:
  - Train ve Validation örneklem büyüklüğü yeterli olduğu halde (`train_trades >= 10` ve `val_trades >= 4`) Train/Validation seçim kapısını geçemeyen; VEYA
  - OOS'a geçip `1.0x` baz maliyette OOS net expectancy $\le 0$ üreten hipotez.
- **`INCONCLUSIVE`**:
  - Train (`< 10` işlem) veya Validation (`< 4` işlem) örneklem büyüklüğü yetersiz olduğu için OOS'a geçemeyen; VEYA
  - OOS'a geçtiği halde OOS işlem sayısı anlamlı istatistiksel çıkarım için yetersiz kalan (`oos_trades < 30`, veya `oos_trades >= 30` olup pozitif expectancy gösterse dahi geniş güven aralığı nedeniyle hem anlamlılık hem örneklem gücü yetersiz kalan) hipotez.
- **`PROMISING`**:
  - Train/Validation kapısını geçip OOS'ta `1.0x` maliyette pozitif net expectancy ($\mathbb{E}[R] > 0$) ve yeterli örneklem (`oos_trades >= 30`) üreten, ANCAK `1.5x` maliyette negatifleşen veya `%95` block-bootstrap güven aralığı alt sınırı $\le 0$ kalan veya 14-hipotez Holm düzeltmesini ($p_{\text{Holm}} < 0.05$) geçemeyen hipotez.
- **`POSITIVE_EDGE_CANDIDATE`**:
  - Train/Validation kapısını geçen, OOS'ta `oos_trades >= 30` üreten, `1.0x` ve `1.5x` maliyetlerde $\mathbb{E}[R] > 0$ kalan, `1.0x` block-bootstrap `%95` CI alt sınırı $> 0$ ve $p_{\text{Holm}} < 0.05$ sağlayan, ANCAK daha önce Stigma'da incelenmiş veri dönemine (`EURUSD` / `USDJPY`) dayanan veya `2.0x` maliyet stresinde / gerçek broker spread belirsizliği altında ek canlı/forward doğrulama gerektiren hipotez.
- **`CONFIRMED_POSITIVE_EDGE`**:
  - **Yalnızca** daha önce hiç kullanılmamış bağımsız temiz parite/OOS penceresinde (`GBPUSD`, `AUDUSD`, `NZDUSD`, `USDCAD`, `USDCHF`), yeterli işlem sayısında (`oos_trades >= 50`), hem `1.0x` hem `1.5x` hem de **`2.0x` maliyet stresinde** (maliyet verisi model varsayımı olduğundan `2.0x` stres dayanıklılığı zorunludur) pozitif expectancy ($\mathbb{E}[R] > 0$, `PF >= 1.15`), block-bootstrap `%95` CI alt sınırı $> 0$ ve 14-hipotez Holm düzeltmesi sonrası $p_{\text{Holm}} < 0.05$ sağlayan hipotez. Bu şartların tamamı sağlanmazsa `CONFIRMED_POSITIVE_EDGE: NONE` ilan edilir.
