# Stigma Phase 1 — Research Integrity Checklist

| Kontrol | Sonuç | Doğrulama Kanıtı |
|---|---|---|
| Baseline integrity | **PASS** | Başlangıç commit (`ededc63870f0ee03e6c2210673384d178079c1b1`), `main` çalışma ağacı ve tüm mevcut kullanıcı değişiklikleri korundu; çalışmalar `phase1/research-integrity-isolation` izole git worktree üzerinde yürütüldü. |
| Strategy identity | **PASS** | `stigma/strategy_identity.py` ile 6 bileşenli benzersiz kimlik (`SOURCE:SYMBOL:TIMEFRAME:STRATEGY_MODE:MACRO_MODE:MODEL_VERSION@CONFIG_HASH`) zorunlu kılındı (`test_strategy_identity_uniqueness_across_all_dimensions`). |
| Tracker isolation | **PASS** | `LivePositionTracker`, `SignalDeduplicator`, `.cursors.json`, `.cooldowns.json` ve `LivePerformanceTracker` benzersiz `strategy_id` ile izole edildi; eski 2 parçalı kayıtlar (`66` cursor, `13` cooldown) `live_positions.quarantine.json` dosyasına yıkıcı olmayan biçimde karantinaya alındı (`test_deduplicator_and_tracker_isolation_no_cross_blocking`, `test_legacy_non_canonical_tracker_keys_quarantined_non_destructively`). |
| Timeframe propagation | **PASS** | `decision.py`, `quant_engine.py`, `backtest_engine.py`, `run_pipeline.py` ve `run_matrix.py` boyunca `M15` ve `H1` açıkça doğrulandı ve aktarıldı; `dynamic_time_stop` içinde sessiz `H1` varsayılanına düşme hatası kaldırıldı (`test_timeframe_propagation_m15_vs_h1_through_decision_and_trigger`, `test_evaluate_feature_window_propagates_m15_from_timeframe_minutes`). |
| Macro causality | **PASS** | `EMA200_Direction` (iç fiyat filtresi) ile `External_Begonya_Macro` (gerçek dış snapshot) ayrıldı; `CausalMacroTimeline` ile `macro_timestamp <= decision_timestamp` şartı zorunlu kılındı; gelecekteki snapshot'ların geçmiş işlemlere atanması engellendi; eksik veriler `NO_DATA` / `UNKNOWN` olarak kaydedildi (`test_macro_causality_blocks_future_snapshots_and_marks_no_data`, `test_ema200_direction_separated_from_external_begonya_macro`). |
| Walk-forward leakage protection | **PASS** | Model/aday seçimi (`select_walk_forward_candidate`) yalnızca `Train` ve `Validation` kurallarına bağlandı; `OOS` ve `Full` metriklerin seçimde kullanılması mimari olarak engellendi; eski kirlenmiş OOS sonuçlarına açık çoklu test ve yeniden kullanım uyarısı eklendi (`test_walk_forward_selection_blocks_oos_and_full_leakage`). |
| Whitelist/discovery separation | **PASS** | Tarihsel `REJECTED` (38) ve `INCONCLUSIVE` (12) sonuçlar korundu; doğrulanmamış 52 evren kombinasyonu `DISCOVERY_CANDIDATE` olarak ayrıldı ve varsayılan tarayıcıdan engellendi; eski 6 strateji `HISTORICAL_WHITELIST_LEAKED_OOS`, yeni araştırma kapsamı ise `FORWARD_CANDIDATE` (8) olarak sınıflandırıldı; Telegram/log çıktıları gerçek sayıları gösteriyor (`test_whitelist_and_discovery_separation_blocks_unapproved_from_scanner`). |
| Config consistency | **PASS** | `configs/research.json` ile kod içi eşikler tek kaynaktan (`stigma/config.py`) birleştirildi; config/code drift giderildi; her deney, sinyal ve işlem kaydına deterministik SHA-256 `config_hash` (`2b3791315279...`) eklendi (`test_configuration_single_source_of_truth_and_hash_sensitivity`). |
| Benchmark attribution | **PASS** | Yeni Schema v3 kayıtları tam `strategy_id`, `config_hash`, `entry_time`, `exit_time`, `gross_r`, `net_r`, `exit_reason` ve `execution_model="OHLC_PAPER_SIMULATION"` içeriyor; eski 172 kayıttaki bilinmeyen alanlar tahmin edilmeden `null` bırakıldı; karşı-olgusal doğrulanmamış filtre vetoları `UNVERIFIED_FILTER_REJECTION` olarak ayrıldı (`verified_counterfactual_correct_rejections_count = 0`) (`test_benchmark_attribution_schema_v3_and_legacy_honesty`). |
| Test suite | **PASS** | Toplam **78 / 78 test geçti, 0 başarısız** (`66` mevcut test + `12` yeni Phase 1 bütünlük testi, `12.07s`). |

---

## Doğrulanmış Pozitif Edge Beyanı

`CONFIRMED_POSITIVE_EDGE: NONE`
