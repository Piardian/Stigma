# Phase 2B — FX H1 Veri Bütünlüğü ve Kaynak Denetim Raporu (`phase2b_fx_data_integrity.md`)

## 1. Veri Kaynağı ve Dondurma (SHA-256 Freeze)

- **Kaynak:** Yerel çevrimdışı MT5 tarihsel veri önbelleği (`PragmaProject/evolution_lab/data_cache_p2c/*_H1.parquet`). Hiçbir canlı broker, MT5 terminali veya dış API bağlantısı kurulmamıştır.
- **Dondurma Dizini:** `data/frozen_phase2b_fx/<SYMBOL>_H1.parquet` (bayt-bayt birebir kopyalanmış ve kaynak dosya ile hedef dosyanın SHA-256 özetlerinin eşitliği doğrulanmıştır).
- **Müdahalesizlik:** Hiçbir eksik bar doldurulmamış (no forward-fill / interpolation), hiçbir fiyat veya zaman damgası değiştirilmemiştir.

## 2. Yedi FX H1 Veri Seti Bütünlük Tablosu

| Parite | Bar Sayısı | Başlangıç (UTC) | Bitiş (UTC) | Duplicate | Monoton | NaN / <=0 | Geometri Hatası | Boşluk >1s (Haftasonu vb.) | Boşluk >4 Gün | En Büyük Boşluk |
|---|---:|---|---|---:|---|---:|---:|---:|---:|---|
| **EURUSD** | 24751 | `2022-12-15 07:00:00+00:00` | `2026-12-04 23:00:00+00:00` | 0 | `True` | 0 / 0 | 0 | 214 | 0 | `3 days 01:00:00` |
| **GBPUSD** | 24753 | `2022-12-15 07:00:00+00:00` | `2026-12-04 23:00:00+00:00` | 0 | `True` | 0 / 0 | 0 | 214 | 0 | `3 days 01:00:00` |
| **USDJPY** | 24751 | `2022-12-15 09:00:00+00:00` | `2026-12-04 23:00:00+00:00` | 0 | `True` | 0 / 0 | 0 | 213 | 0 | `3 days 01:00:00` |
| **AUDUSD** | 24754 | `2022-12-15 03:00:00+00:00` | `2026-12-04 23:00:00+00:00` | 0 | `True` | 0 / 0 | 0 | 216 | 0 | `3 days 01:00:00` |
| **NZDUSD** | 24756 | `2022-12-15 06:00:00+00:00` | `2026-12-04 23:00:00+00:00` | 0 | `True` | 0 / 0 | 0 | 213 | 0 | `3 days 01:00:00` |
| **USDCAD** | 24751 | `2022-12-15 02:00:00+00:00` | `2026-12-04 23:00:00+00:00` | 0 | `True` | 0 / 0 | 0 | 217 | 0 | `3 days 01:00:00` |
| **USDCHF** | 24754 | `2022-12-15 03:00:00+00:00` | `2026-12-04 23:00:00+00:00` | 0 | `True` | 0 / 0 | 0 | 215 | 0 | `3 days 01:00:00` |

## 3. SHA-256 Dosya Özetleri ve Kronolojik Bölmeler (60% Train / 20% Val / 20% OOS)

| Parite | SHA-256 | Train Sonu (60%) | Validation Aralığı (20%) | Kilitli OOS Aralığı (20%) |
|---|---|---|---|---|
| **EURUSD** | `da743d8e6f1b5ddef41b0125cc8159a0cc54e994bb9eb4de734e53bf8913ae69` | `2025-05-05 10:00:00+00:00` (14850 bar) | `2025-05-05 11:00:00+00:00` .. `2026-02-19 16:00:00+00:00` (4950 bar) | `2026-02-19 17:00:00+00:00` .. `2026-12-04 23:00:00+00:00` (4951 bar) |
| **GBPUSD** | `fbc9cf709595c63a67bc82923056bd3c526b94c7fd334e2c8bdb96884d47be55` | `2025-05-05 09:00:00+00:00` (14851 bar) | `2025-05-05 10:00:00+00:00` .. `2026-02-19 16:00:00+00:00` (4951 bar) | `2026-02-19 17:00:00+00:00` .. `2026-12-04 23:00:00+00:00` (4951 bar) |
| **USDJPY** | `a89af961e69923eae25a3b5fce58ac1a834dfc77cb89c35e66dc2edc4229e4ae` | `2025-05-05 10:00:00+00:00` (14850 bar) | `2025-05-05 11:00:00+00:00` .. `2026-02-19 16:00:00+00:00` (4950 bar) | `2026-02-19 17:00:00+00:00` .. `2026-12-04 23:00:00+00:00` (4951 bar) |
| **AUDUSD** | `eafbe8a2e0c97e2c53a35d49d4fc4cfc52498477da3c3ce4eefdf25d827240da` | `2025-05-05 09:00:00+00:00` (14852 bar) | `2025-05-05 10:00:00+00:00` .. `2026-02-19 16:00:00+00:00` (4951 bar) | `2026-02-19 17:00:00+00:00` .. `2026-12-04 23:00:00+00:00` (4951 bar) |
| **NZDUSD** | `f9a7b5b5555d3137c014430c5bc00f2a71091db3871558f532e224544b2fe3e5` | `2025-05-05 08:00:00+00:00` (14853 bar) | `2025-05-05 09:00:00+00:00` .. `2026-02-19 15:00:00+00:00` (4951 bar) | `2026-02-19 16:00:00+00:00` .. `2026-12-04 23:00:00+00:00` (4952 bar) |
| **USDCAD** | `7d149ee51350eca725ae6d649b226780145bb28a757f726b7edcea1d9072141a` | `2025-05-05 10:00:00+00:00` (14850 bar) | `2025-05-05 11:00:00+00:00` .. `2026-02-19 16:00:00+00:00` (4950 bar) | `2026-02-19 17:00:00+00:00` .. `2026-12-04 23:00:00+00:00` (4951 bar) |
| **USDCHF** | `aecd31ab8b5f77a43943f700b70afc6f68a1b22dd7c77c36f1de4c4c80011d69` | `2025-05-05 09:00:00+00:00` (14852 bar) | `2025-05-05 10:00:00+00:00` .. `2026-02-19 16:00:00+00:00` (4951 bar) | `2026-02-19 17:00:00+00:00` .. `2026-12-04 23:00:00+00:00` (4951 bar) |

## 4. Tarihsel Spread, Komisyon ve Slippage Verisi Denetimi (Maliyet Belirsizliği)

Parquet dosyalarındaki `spread_price` sütunu incelenmiş ve **güvenilir tam-tarihsel spread kaydı OLMADIĞI** tespit edilmiştir:

| Parite | `spread_price > 0` Bar Sayısı | Kapsama Oranı (%) | Sıfır (`0.0`) Bar Sayısı | Sıfır Olmayan Medyan | Sıfır Olmayan Ortalama | Maksimum Spread | Tam Tarihsel Güvenilirlik |
|---|---:|---:|---:|---:|---:|---:|---|
| **EURUSD** | 1073 | %4.34 | 23678 | 0.000110 | 0.000139 | 0.002560 | **HAYIR (Eksik/Kısmi)** |
| **GBPUSD** | 2125 | %8.58 | 22628 | 0.000030 | 0.000184 | 0.003975 | **HAYIR (Eksik/Kısmi)** |
| **USDJPY** | 1338 | %5.41 | 23413 | 0.017000 | 0.021200 | 0.316500 | **HAYIR (Eksik/Kısmi)** |
| **AUDUSD** | 2516 | %10.16 | 22238 | 0.000010 | 0.000091 | 0.002470 | **HAYIR (Eksik/Kısmi)** |
| **NZDUSD** | 13564 | %54.79 | 11192 | 0.000020 | 0.000044 | 0.004020 | **HAYIR (Eksik/Kısmi)** |
| **USDCAD** | 15084 | %60.94 | 9667 | 0.000020 | 0.000042 | 0.003425 | **HAYIR (Eksik/Kısmi)** |
| **USDCHF** | 13974 | %56.45 | 10780 | 0.000020 | 0.000059 | 0.003200 | **HAYIR (Eksik/Kısmi)** |

### Maliyet Modeli Sonucu ve Açık Belirsizlik Beyanı
1. **Gerçek komisyon ve gerçek gerçekleşen slippage (fill-level execution slippage)** yerel veri dosyalarında mevcut değildir.
2. `spread_price` sütunu barların %39 ila %95.7'sinde `0.0` değerindedir (yalnızca son dönemdeki sınırlı barlarda sıfırdan farklıdır ve NZDUSD/USDCAD/USDCHF'de sıfır olmayan medyan 0.2 pip gibi gerçek dışı dar ham değerler içermektedir). Bu sütunu doğrudan tarihsel maliyet olarak kullanmak, geçmiş işlemlerin %40-%95'ini **sıfır spread** ile simüle ederek yapay pozitif edge yaratacaktır.
3. Bu nedenle:
   - Baz (`1.0x`) senaryoda Stigma'nın mevcut kilitli parametrik round-trip maliyet tablosu (`COSTS`: spread + komisyon + slippage toplamı; örn. EURUSD 1.6 pip, GBPUSD 2.1 pip, USDJPY 2.0 pip, AUDUSD 1.9 pip, USDCAD 1.9 pip, USDCHF 1.9 pip, NZDUSD 2.2 pip) kullanılmıştır; ancak **bu tablo doğrulanmış broker fill verisi DEĞİL, model varsayımıdır**.
   - Ayrıca dosyalarda `spread_price > 0` olan barlarda gözlenen yüksek spread sıçramalarını ve gerçek piyasa sürtünmesini test etmek için **`1.5x` ve `2.0x` maliyet stres senaryoları** (ve ek olarak bar bazlı `max(model_spread, observed_spread_price)` hibrit kontrolü) zorunlu dayanıklılık testi olarak uygulanmıştır.

## 5. Daha Önce Kullanılmış Veri Dönemleri ve Bağımsızlık Denetimi

Araştırma dürüstlüğü kuralı gereği her paritenin daha önceki Stigma aşamalarında incelenip incelenmediği açıkça ayrılmıştır:

- **Daha Önce İncelenmiş (Tam Bağımsız Yeni Kanıt Sayılamayacak) Pariteler (2/7):**
  - `USDJPY H1`: Hem geçmiş Phase 5 (`walk_forward_matrix.json`) matrisinde incelenmiş hem de Phase 2A'da Train+Validation (%80) bölmesi çalıştırılmıştır (`INCONCLUSIVE`). Phase 2A'da son %20 OOS penceresine dokunulmamış olsa bile, Phase 5 geçmişte örtüşen dönemi taradığı için tam bağımsız yeni keşif sayılamaz.
  - `EURUSD H1`: Phase 2A'da çalıştırılmamıştır, ancak geçmiş Phase 5 `walk_forward_matrix.json` içinde örtüşen tarihsel dönemde çalıştırılmıştır (`REJECTED`).
- **Stigma'da İlk Kez Test Edilen Temiz Yerel Pariteler (5/7):**
  - `GBPUSD H1`, `AUDUSD H1`, `NZDUSD H1`, `USDCAD H1`, `USDCHF H1`: Ne geçmiş Phase 5 `walk_forward_matrix.json` matrisinde (yalnızca 0-işlemli `build_full_universe.py` şablonunda yer almış, hiç backtest edilmemiştir) ne de Phase 2A'da çalıştırılmıştır. Bu 5 paritenin OOS pencereleri Stigma OU motoru tarafından daha önce hiç görülmemiştir.
- **Ortak Kısıt:** Tüm 7 dosya yerel MT5 önbelleğinden geldiği için broker sunucu saat dilimi (UTC etiketi) ve OHLC bar içi tick sırası belirsizliği (`OHLC_BAR_SIMULATION`) tüm pariteler için geçerlidir.
