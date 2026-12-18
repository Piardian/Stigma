# Phase 2B — FX H1 Kilitli OOS Koruma ve Çoklu Test Raporu (`phase2b_fx_oos.md`)

## 1. OOS Geçiş Kapısı Sonucu (`0 / 14` Aday Kilitlendi)

Ön-kayıt protokolü (`reports/phase2b_fx_preregistration.md`, Bölüm 4) uyarınca:
> *"Bir hipotez önceden belirlenmiş Train/Validation kriterlerini karşılamazsa OOS'a geçme."*

- Aşama 1 sonucunda **14 hipotezin hiçbirisi (`0 / 14`)** `select_walk_forward_candidate` kapısını geçememiştir (`6 REJECTED`, `8 INCONCLUSIVE`).
- `reports/phase2b_locked_candidates.json` dosyası `"locked_count": 0` olarak kilitlenmiştir.
- Dolayısıyla **7 FX paritesinin tamamında son %20 OOS penceresi (~19 Şubat 2026 – 4 Aralık 2026, parite başına ~4,951 H1 bar) HİÇ ÇALIŞTIRILMAMIŞ ve %100 TEMİZ/DOKUNULMAMIŞ olarak korunmuştur.**

## 2. 14 Hipotezin OOS Koruma ve Holm Çoklu Test Durum Tablosu

| # | Hipotez | `StrategyIdentity` | Parite Geçmişi | Train/Val Kapı Sonucu | OOS Çalıştırıldı mı? | OOS Ham $p$ | Holm $p_{\text{Holm}}$ ($M=14$) |
|---|---|---|---|---|---|---|---|
| **H01** | `EURUSD_H1_OU_ONLY_Autonomous` | `LOCAL_FROZEN:EURUSD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Önceden İncelenmiş (Phase 5/2A) | `REJECTED` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H02** | `EURUSD_H1_OU_ONLY_EMA200_Direction` | `LOCAL_FROZEN:EURUSD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Önceden İncelenmiş (Phase 5/2A) | `INCONCLUSIVE` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H03** | `GBPUSD_H1_OU_ONLY_Autonomous` | `LOCAL_FROZEN:GBPUSD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `REJECTED` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H04** | `GBPUSD_H1_OU_ONLY_EMA200_Direction` | `LOCAL_FROZEN:GBPUSD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `INCONCLUSIVE` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H05** | `USDJPY_H1_OU_ONLY_Autonomous` | `LOCAL_FROZEN:USDJPY:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Önceden İncelenmiş (Phase 5/2A) | `INCONCLUSIVE` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H06** | `USDJPY_H1_OU_ONLY_EMA200_Direction` | `LOCAL_FROZEN:USDJPY:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Önceden İncelenmiş (Phase 5/2A) | `INCONCLUSIVE` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H07** | `AUDUSD_H1_OU_ONLY_Autonomous` | `LOCAL_FROZEN:AUDUSD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `INCONCLUSIVE` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H08** | `AUDUSD_H1_OU_ONLY_EMA200_Direction` | `LOCAL_FROZEN:AUDUSD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `INCONCLUSIVE` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H09** | `NZDUSD_H1_OU_ONLY_Autonomous` | `LOCAL_FROZEN:NZDUSD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `REJECTED` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H10** | `NZDUSD_H1_OU_ONLY_EMA200_Direction` | `LOCAL_FROZEN:NZDUSD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `INCONCLUSIVE` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H11** | `USDCAD_H1_OU_ONLY_Autonomous` | `LOCAL_FROZEN:USDCAD:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `REJECTED` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H12** | `USDCAD_H1_OU_ONLY_EMA200_Direction` | `LOCAL_FROZEN:USDCAD:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `REJECTED` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H13** | `USDCHF_H1_OU_ONLY_Autonomous` | `LOCAL_FROZEN:USDCHF:H1:OU_ONLY:Autonomous:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `REJECTED` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |
| **H14** | `USDCHF_H1_OU_ONLY_EMA200_Direction` | `LOCAL_FROZEN:USDCHF:H1:OU_ONLY:EMA200_Direction:stigma-phase1-v1@59e7cb6361e0` | Temiz (İlk Kez) | `INCONCLUSIVE` | **`HAYIR (Korundu)`** | `1.0000` | `1.0000` |

## 3. Neden OOS'a Zorla Bakılmaması Kritik Araştırma Bütünlüğüdür?

14 hipotez arasından Train/Validation'da elenen stratejileri yine de OOS üzerinde çalıştırıp içerisinden rastlantısal olarak OOS'ta iyi çıkan 1–2 pariteyi raporlamak, doğrudan **OOS seçim sızıntısı (selection bias / p-hacking)** anlamına gelir. Kilitli OOS pencerelerinin dokunulmadan bırakılması sayesinde `GBPUSD`, `AUDUSD`, `NZDUSD`, `USDCAD` ve `USDCHF` üzerindeki 2026 OOS pencereleri gelecekteki yeni ve farklı bir hipotez için bağımsız doğrulama değerini korumaktadır.
