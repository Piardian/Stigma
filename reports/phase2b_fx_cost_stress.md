# Phase 2B — FX H1 Maliyet Belirsizliği ve `1.0x / 1.5x / 2.0x` Stres Raporu (`phase2b_fx_cost_stress.md`)

## 1. Maliyet Verisi Gerçekliği ve Belirsizlik Uyarısı

- Yerel parquet dosyalarındaki `spread_price` sütunu barların %39.1 ila %95.7'sinde `0.0` olduğundan ve gerçek komisyon / fill-slippage kayıtları bulunmadığından, kullanılan `1.0x` baz maliyetler **doğrulanmış tarihsel broker maliyeti DEĞİL, parametrik model varsayımıdır**.
- Maliyet artışının iki kanallı etkisi vardır:
  1. **Doğrudan Net R Aşınması:** Açılan her işlemde `net_r = (gross_pnl - cost) / initial_risk` düşer.
  2. **Ön-Giriş Maliyet Kapısı (`min_risk_to_cost_multiple = 3.5`, `min_net_rr_tp2 = 1.6`):** Maliyet `1.5x` ve `2.0x` seviyesine çıktığında dar ATR'li barlarda açılacak işlemler kapı tarafından veto edilir (`rejected_high_cost_to_sl`), bu nedenle işlem sayısı da düşer.
- Hiçbir hipotez Train+Validation kapısını geçip OOS'a kilitlenemediği için OOS verisine dokunulmamış; `1.0x`, `1.5x` ve `2.0x` maliyet stres testleri tüm 14 hipotezin tamamında ilk %80 (Train + Validation) verisi üzerinde eksiksiz çalıştırılmıştır.

## 2. 14 Hipotezin `1.0x`, `1.5x` ve `2.0x` Maliyet Stresi Karşılaştırma Tablosu (Train+Validation %80)

| # | Hipotez | `1.0x` İşlem | `1.0x` Net E[R] | `1.0x` Net R | `1.0x` PF | `1.5x` İşlem | `1.5x` Net E[R] | `1.5x` Net R | `1.5x` PF | `2.0x` İşlem | `2.0x` Net E[R] | `2.0x` Net R | `2.0x` PF | `2.0x` Block-Boot %95 CI |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| **H01** | `EURUSD_H1_OU_ONLY_Autonomous` | 35 | `+0.037` | `+1.29` | `1.09` | 35 | `-0.005` | `-0.18` | `0.99` | 33 | `-0.048` | `-1.59` | `0.89` | `[-0.312, +0.268]` |
| **H02** | `EURUSD_H1_OU_ONLY_EMA200_Direction` | 13 | `-0.091` | `-1.19` | `0.78` | 13 | `-0.129` | `-1.67` | `0.70` | 13 | `-0.166` | `-2.16` | `0.62` | `[-0.466, +0.148]` |
| **H03** | `GBPUSD_H1_OU_ONLY_Autonomous` | 35 | `+0.038` | `+1.34` | `1.08` | 35 | `-0.008` | `-0.27` | `0.98` | 35 | `-0.054` | `-1.89` | `0.89` | `[-0.320, +0.224]` |
| **H04** | `GBPUSD_H1_OU_ONLY_EMA200_Direction` | 16 | `-0.034` | `-0.55` | `0.93` | 16 | `-0.082` | `-1.31` | `0.84` | 16 | `-0.129` | `-2.07` | `0.76` | `[-0.508, +0.271]` |
| **H05** | `USDJPY_H1_OU_ONLY_Autonomous` | 25 | `+0.477` | `+11.92` | `3.70` | 25 | `+0.448` | `+11.21` | `3.44` | 25 | `+0.420` | `+10.50` | `3.21` | `[+0.106, +0.718]` |
| **H06** | `USDJPY_H1_OU_ONLY_EMA200_Direction` | 17 | `+0.424` | `+7.20` | `3.68` | 17 | `+0.393` | `+6.69` | `3.39` | 17 | `+0.363` | `+6.17` | `3.13` | `[+0.045, +0.688]` |
| **H07** | `AUDUSD_H1_OU_ONLY_Autonomous` | 25 | `+0.038` | `+0.94` | `1.12` | 25 | `-0.015` | `-0.37` | `0.96` | 23 | `-0.025` | `-0.57` | `0.93` | `[-0.319, +0.277]` |
| **H08** | `AUDUSD_H1_OU_ONLY_EMA200_Direction` | 15 | `+0.216` | `+3.25` | `2.35` | 15 | `+0.161` | `+2.42` | `1.88` | 13 | `+0.207` | `+2.69` | `2.37` | `[-0.059, +0.472]` |
| **H09** | `NZDUSD_H1_OU_ONLY_Autonomous` | 26 | `+0.083` | `+2.17` | `1.25` | 23 | `+0.051` | `+1.18` | `1.14` | 18 | `-0.090` | `-1.62` | `0.81` | `[-0.428, +0.256]` |
| **H10** | `NZDUSD_H1_OU_ONLY_EMA200_Direction` | 16 | `+0.179` | `+2.86` | `1.74` | 14 | `+0.188` | `+2.63` | `1.76` | 10 | `-0.021` | `-0.21` | `0.94` | `[-0.466, +0.441]` |
| **H11** | `USDCAD_H1_OU_ONLY_Autonomous` | 35 | `+0.120` | `+4.20` | `1.35` | 35 | `+0.070` | `+2.44` | `1.19` | 33 | `+0.036` | `+1.18` | `1.09` | `[-0.333, +0.394]` |
| **H12** | `USDCAD_H1_OU_ONLY_EMA200_Direction` | 19 | `+0.109` | `+2.07` | `1.36` | 19 | `+0.059` | `+1.12` | `1.19` | 18 | `+0.008` | `+0.14` | `1.02` | `[-0.326, +0.344]` |
| **H13** | `USDCHF_H1_OU_ONLY_Autonomous` | 33 | `-0.163` | `-5.37` | `0.62` | 33 | `-0.217` | `-7.15` | `0.53` | 31 | `-0.306` | `-9.47` | `0.40` | `[-0.516, -0.095]` |
| **H14** | `USDCHF_H1_OU_ONLY_EMA200_Direction` | 20 | `-0.421` | `-8.42` | `0.28` | 20 | `-0.478` | `-9.57` | `0.23` | 18 | `-0.625` | `-11.24` | `0.14` | `[-0.926, -0.320]` |

## 3. Bölme Bazlı (`Train` vs `Validation`) `2.0x` Maliyet Dayanıklılığı

| # | Hipotez | `2.0x` Train İşlem | `2.0x` Train E[R] | `2.0x` Train PF | `2.0x` Val İşlem | `2.0x` Val E[R] | `2.0x` Val PF | `2.0x` Dayanıklılık Özeti |
|---|---|---:|---:|---:|---:|---:|---:|---|
| **H01** | `EURUSD_H1_OU_ONLY_Autonomous` | 25 | `+0.041` | `1.10` | 8 | `-0.326` | `0.38` | **BAŞARISIZ (Negatif Bölme)** |
| **H02** | `EURUSD_H1_OU_ONLY_EMA200_Direction` | 10 | `-0.095` | `0.77` | 3 | `-0.403` | `0.28` | **ÖRNEKLEM YETERSİZ (Val < 4)** |
| **H03** | `GBPUSD_H1_OU_ONLY_Autonomous` | 29 | `-0.045` | `0.91` | 6 | `-0.095` | `0.84` | **BAŞARISIZ (Negatif Bölme)** |
| **H04** | `GBPUSD_H1_OU_ONLY_EMA200_Direction` | 15 | `-0.060` | `0.88` | 1 | `-1.176` | `0.00` | **ÖRNEKLEM YETERSİZ (Val < 4)** |
| **H05** | `USDJPY_H1_OU_ONLY_Autonomous` | 24 | `+0.418` | `3.11` | 1 | `+0.472` | `inf` | **ÖRNEKLEM YETERSİZ (Val < 4)** |
| **H06** | `USDJPY_H1_OU_ONLY_EMA200_Direction` | 16 | `+0.356` | `2.97` | 1 | `+0.472` | `inf` | **ÖRNEKLEM YETERSİZ (Val < 4)** |
| **H07** | `AUDUSD_H1_OU_ONLY_Autonomous` | 20 | `-0.019` | `0.95` | 3 | `-0.065` | `0.81` | **ÖRNEKLEM YETERSİZ (Val < 4)** |
| **H08** | `AUDUSD_H1_OU_ONLY_EMA200_Direction` | 10 | `+0.289` | `4.05` | 3 | `-0.065` | `0.81` | **ÖRNEKLEM YETERSİZ (Val < 4)** |
| **H09** | `NZDUSD_H1_OU_ONLY_Autonomous` | 15 | `-0.016` | `0.97` | 3 | `-0.461` | `0.14` | **ÖRNEKLEM YETERSİZ (Val < 4)** |
| **H10** | `NZDUSD_H1_OU_ONLY_EMA200_Direction` | 8 | `-0.001` | `1.00` | 2 | `-0.100` | `0.53` | **ÖRNEKLEM YETERSİZ (Val < 4)** |
| **H11** | `USDCAD_H1_OU_ONLY_Autonomous` | 25 | `+0.166` | `1.46` | 8 | `-0.371` | `0.24` | **BAŞARISIZ (Negatif Bölme)** |
| **H12** | `USDCAD_H1_OU_ONLY_EMA200_Direction` | 12 | `+0.184` | `1.60` | 6 | `-0.344` | `0.22` | **BAŞARISIZ (Negatif Bölme)** |
| **H13** | `USDCHF_H1_OU_ONLY_Autonomous` | 25 | `-0.292` | `0.40` | 6 | `-0.363` | `0.41` | **BAŞARISIZ (Negatif Bölme)** |
| **H14** | `USDCHF_H1_OU_ONLY_EMA200_Direction` | 15 | `-0.604` | `0.15` | 3 | `-0.728` | `0.11` | **ÖRNEKLEM YETERSİZ (Val < 4)** |

## 4. Maliyet Stresi Değerlendirmesi

1. **Hiçbir hipotez hem Train hem yeterli örneklemli Validation bölmesinde `2.0x` maliyete dayanamamıştır (`0 / 14`).**
2. `GBPUSD Autonomous` (`H03`) ve `AUDUSD Autonomous` (`H07`) gibi `1.0x` maliyette başa baş / hafif pozitif görünen pariteler `2.0x` maliyette hızla sıfır veya negatife düşmektedir.
3. `NZDUSD` (`H09`, `H10`) paritesinde maliyet `2.0x`'e (4.4 pip) çıktığında `min_risk_to_cost_multiple = 3.5` filtresi devreye girerek düşük volatiliteli işlemlerin önemli bir kısmını engellemekte ve toplam işlem sayısını keskin biçimde düşürmektedir.
4. Birleşik Train+Val toplamında `2.0x` maliyette pozitif kalan birkaç kol (`USDJPY`, `AUDUSD EMA200`, `USDCAD`) ya Validation döneminde negatif getiri üretmiş (`USDCAD`) ya da Validation'da yalnızca 1–3 işlem üretebildiği için (`USDJPY`, `AUDUSD`) istatistiksel olarak doğrulanamamıştır.
