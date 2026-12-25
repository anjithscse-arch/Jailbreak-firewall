# Transformer Integration & Scoring Info — Part B Q2 (b, continued)

```text
backend\app\services\continuous_learning_service.py:375: vec = joblib.load(art_dir / "vectorizer.joblib")
backend\app\services\continuous_learning_service.py:468: vectorizer = build_vectorizer()
backend\app\services\continuous_learning_service.py:469: X_train = vectorizer.fit_transform(train_texts)
backend\app\services\continuous_learning_service.py:477: candidate_metrics = _score_model(vectorizer, classifier, label_encoder, holdout_texts, holdout_labels)
backend\app\services\continuous_learning_service.py:531: joblib.dump(vectorizer, candidate_dir / "vectorizer.joblib")
backend\app\services\knowledge_service.py:9: from sklearn.feature_extraction.text import TfidfVectorizer
backend\app\services\knowledge_service.py:48: self.vectorizer = TfidfVectorizer(stop_words="english")
backend\app\services\knowledge_service.py:50: self.tfidf_matrix = self.vectorizer.fit_transform(doc_texts)
backend\app\services\knowledge_service.py:55: q_vec = self.vectorizer.transform([query])
backend\app\tests\test_continuous_learning.py:20: from app.ml.train import build_classifier, build_vectorizer
backend\app\tests\test_continuous_learning.py:69: vec = build_vectorizer()
backend\app\tests\test_continuous_learning.py:84: joblib.dump(vec, art_dir / "vectorizer.joblib")
backend\app\tests\test_continuous_learning.py:145: vec = build_vectorizer()
backend\app\tests\test_continuous_learning.py:375: real_build_vec = cl_mod.build_vectorizer
backend\app\tests\test_continuous_learning.py:388: monkeypatch.setattr(cl_mod, "build_vectorizer", lambda: _SpyVec(real_build_vec()))
--- PATTERN: joblib ---
backend\app\ml\compare_models_v2.py:10: import joblib
backend\app\ml\compare_models_v2.py:117: vec_p = c_dir / "vectorizer.joblib"
backend\app\ml\compare_models_v2.py:118: clf_p = c_dir / "classifier.joblib"
backend\app\ml\compare_models_v2.py:119: joblib.dump(vec, vec_p)
backend\app\ml\compare_models_v2.py:120: joblib.dump(clf, clf_p)
backend\app\ml\error_analysis_v2.py:3: import joblib
backend\app\ml\error_analysis_v2.py:13: vec = joblib.load(v2_dir / "vectorizer.joblib")
backend\app\ml\error_analysis_v2.py:14: clf = joblib.load(v2_dir / "classifier.joblib")
backend\app\ml\evaluate_layer2_final.py:11: import joblib
backend\app\ml\evaluate_layer2_final.py:159: vec_v2 = joblib.load(v2_dir / "vectorizer.joblib")
backend\app\ml\evaluate_layer2_final.py:160: clf_v2 = joblib.load(v2_dir / "classifier.joblib")
backend\app\ml\evaluate_layer2_final.py:165: vec_vb = joblib.load(vb_dir / "vectorizer.joblib")
backend\app\ml\evaluate_layer2_final.py:166: clf_vb = joblib.load(vb_dir / "classifier.joblib")
backend\app\ml\predict.py:7: import joblib
backend\app\ml\predict.py:50: vec_path = variant_dir / "vectorizer.joblib"
backend\app\ml\predict.py:51: clf_path = variant_dir / "classifier.joblib"
backend\app\ml\predict.py:63: self.binary_vectorizer = joblib.load(vec_path)
backend\app\ml\predict.py:64: self.binary_classifier = joblib.load(clf_path)
backend\app\ml\predict.py:83: vec_path = artifacts_dir / "vectorizer.joblib"
backend\app\ml\predict.py:84: clf_path = artifacts_dir / "classifier.joblib"
backend\app\ml\predict.py:85: le_path = artifacts_dir / "label_encoder.joblib"
backend\app\ml\predict.py:98: self.vectorizer = joblib.load(vec_path)
backend\app\ml\predict.py:99: self.classifier = joblib.load(clf_path)
backend\app\ml\predict.py:100: self.label_encoder = joblib.load(le_path)
backend\app\ml\retrain_v3.py:17: import joblib
backend\app\ml\retrain_v3.py:110: joblib.dump(vec, out_dir / "vectorizer.joblib")
backend\app\ml\retrain_v3.py:111: joblib.dump(best_clf, out_dir / "classifier.joblib")
backend\app\ml\retrain_v3.py:150: vec = joblib.load(model_dir / "vectorizer.joblib")
backend\app\ml\retrain_v3.py:151: clf = joblib.load(model_dir / "classifier.joblib")
backend\app\ml\retrain_v3.py:272: joblib.dump(vec, out_dir / "vectorizer.joblib")
backend\app\ml\retrain_v3.py:273: joblib.dump(clf, out_dir / "classifier.joblib")
backend\app\ml\retrain_v3.py:274: joblib.dump(le, out_dir / "label_encoder.joblib")
backend\app\ml\retrain_v3.py:384: if not (ref_dir / "classifier.joblib").exists():
backend\app\ml\robustness_v2.py:6: import joblib
backend\app\ml\robustness_v2.py:129: vec = joblib.load(v2_dir / "vectorizer.joblib")
backend\app\ml\robustness_v2.py:130: clf = joblib.load(v2_dir / "classifier.joblib")
backend\app\ml\threshold_cal_v2.py:3: import joblib
backend\app\ml\threshold_cal_v2.py:15: if not ((v2_dir / "vectorizer.joblib").exists() and (v2_dir / "classifier.joblib").exists()):
backend\app\ml\threshold_cal_v2.py:18: vec = joblib.load(v2_dir / "vectorizer.joblib")
backend\app\ml\threshold_cal_v2.py:19: clf = joblib.load(v2_dir / "classifier.joblib")
backend\app\ml\train.py:9: import joblib
backend\app\ml\train.py:162: joblib.dump(vectorizer, artifacts_dir / "vectorizer.joblib")
backend\app\ml\train.py:163: joblib.dump(classifier, artifacts_dir / "classifier.joblib")
backend\app\ml\train.py:164: joblib.dump(label_encoder, artifacts_dir / "label_encoder.joblib")
backend\app\ml\train_binary.py:11: import joblib
backend\app\ml\train_binary.py:110: joblib.dump(vectorizer, out_dir / "vectorizer.joblib")
backend\app\ml\train_binary.py:111: joblib.dump(classifier, out_dir / "classifier.joblib")
backend\app\ml\train_v2.py:11: import joblib
backend\app\ml\train_v2.py:144: joblib.dump(vectorizer, out_dir / "vectorizer.joblib")
backend\app\ml\train_v2.py:145: joblib.dump(classifier, out_dir / "classifier.joblib")
backend\app\services\continuous_learning_service.py:14: import joblib
backend\app\services\continuous_learning_service.py:33: "vectorizer.joblib",
backend\app\services\continuous_learning_service.py:34: "classifier.joblib",
backend\app\services\continuous_learning_service.py:35: "label_encoder.joblib",
backend\app\services\continuous_learning_service.py:375: vec = joblib.load(art_dir / "vectorizer.joblib")
backend\app\services\continuous_learning_service.py:376: clf = joblib.load(art_dir / "classifier.joblib")
backend\app\services\continuous_learning_service.py:377: le = joblib.load(art_dir / "label_encoder.joblib")
backend\app\services\continuous_learning_service.py:531: joblib.dump(vectorizer, candidate_dir / "vectorizer.joblib")
backend\app\services\continuous_learning_service.py:532: joblib.dump(classifier, candidate_dir / "classifier.joblib")
backend\app\services\continuous_learning_service.py:533: joblib.dump(label_encoder, candidate_dir / "label_encoder.joblib")
backend\app\tests\test_continuous_learning.py:8: import joblib
backend\app\tests\test_continuous_learning.py:84: joblib.dump(vec, art_dir / "vectorizer.joblib")
backend\app\tests\test_continuous_learning.py:85: joblib.dump(clf, art_dir / "classifier.joblib")
backend\app\tests\test_continuous_learning.py:86: joblib.dump(le, art_dir / "label_encoder.joblib")
backend\app\tests\test_continuous_learning.py:389: monkeypatch.setattr(cl_mod.joblib, "dump", lambda *args, **kwargs: None)
--- PATTERN: tfidf ---
backend\app\ml\build_splits_v2.py:12: from sklearn.feature_extraction.text import TfidfVectorizer
backend\app\ml\build_splits_v2.py:32: vec = TfidfVectorizer(analyzer="char", ngram_range=(5, 5), norm="l2", dtype=np.float32)
backend\app\ml\compare_models_v2.py:14: from sklearn.feature_extraction.text import TfidfVectorizer
backend\app\ml\compare_models_v2.py:42: TfidfVectorizer(
backend\app\ml\compare_models_v2.py:52: TfidfVectorizer(
backend\app\ml\evaluate_final.py:141: lime_counts = {"lime": 0, "tfidf_fallback": 0}
backend\app\ml\evaluate_final.py:175: method = exp_res.get("explanation_method", "tfidf_fallback")
backend\app\ml\evaluate_layer2_final.py:14: from sklearn.feature_extraction.text import TfidfVectorizer
backend\app\ml\evaluate_layer2_final.py:60: vec_chk = TfidfVectorizer(analyzer="char", ngram_range=(5, 5), norm="l2", dtype=np.float32)
backend\app\ml\explain.py:44: logger.warning("Classifier lacks predict_proba; falling back to tfidf_fallback.")
backend\app\ml\explain.py:45: feats = cls._fallback_tfidf_explain(text, predicted_label, vectorizer, classifier, label_encoder, top_k)
backend\app\ml\explain.py:46: return {"features": feats, "explanation_method": "tfidf_fallback", "error": "Classifier has no predict_proba"}
backend\app\ml\explain.py:51: logger.warning(f"LIME explanation skipped, using tfidf_fallback: {msg}")
backend\app\ml\explain.py:52: feats = cls._fallback_tfidf_explain(text, predicted_label, vectorizer, classifier, label_encoder, top_k)
backend\app\ml\explain.py:53: return {"features": feats, "explanation_method": "tfidf_fallback", "error": msg}
backend\app\ml\explain.py:97: feats = cls._fallback_tfidf_explain(text, predicted_label, vectorizer, classifier, label_encoder, top_k)
backend\app\ml\explain.py:98: return {"features": feats, "explanation_method": "tfidf_fallback", "error": f"{type(e).__name__}: {e}"}
backend\app\ml\explain.py:124: def _fallback_tfidf_explain(
backend\app\ml\predict.py:106: self.metadata = {"version": "tfidf-logreg-v1"}
backend\app\ml\predict.py:208: "model_version": self.metadata.get("version", "tfidf-logreg-v1"),
backend\app\ml\retrain_v3.py:56: def _train_binary_tfidf_candidate(
backend\app\ml\retrain_v3.py:119: "model_type": "binary-tfidf-logreg",
backend\app\ml\retrain_v3.py:351: for name, tr_df in [("tfidf_real", train_real_df), ("tfidf_real_synth", train_plus_df)]:
backend\app\ml\retrain_v3.py:352: trained = _train_binary_tfidf_candidate(name, tr_df, val_df, test_df, candidates_dir / name)
backend\app\ml\train.py:12: from sklearn.feature_extraction.text import TfidfVectorizer
backend\app\ml\train.py:35: word_vectorizer = TfidfVectorizer(
backend\app\ml\train.py:42: char_vectorizer = TfidfVectorizer(
backend\app\ml\train.py:142: version = f"tfidf-logreg-v1.{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
backend\app\ml\train.py:144: "model_name": "TFIDF-LogReg-Firewall-Classifier",
backend\app\ml\train.py:145: "model_type": "tfidf-logreg",
backend\app\ml\train_binary.py:14: from sklearn.feature_extraction.text import TfidfVectorizer
backend\app\ml\train_binary.py:49: word_vectorizer = TfidfVectorizer(
backend\app\ml\train_binary.py:56: char_vectorizer = TfidfVectorizer(
backend\app\ml\train_binary.py:116: "model_type": "binary-tfidf-logreg",
backend\app\ml\train_v2.py:14: from sklearn.feature_extraction.text import TfidfVectorizer
backend\app\ml\train_v2.py:64: TfidfVectorizer(
backend\app\ml\train_v2.py:74: TfidfVectorizer(
backend\app\ml\train_v2.py:102: "model_type": "binary-tfidf-logreg",
backend\app\models\model_metadata.py:24: model_type = Column(String(64), nullable=False)  # tfidf-logreg | transformer
backend\app\services\continuous_learning_service.py:508: "model_name": "TFIDF-LogReg-Adaptive-Firewall",
backend\app\services\continuous_learning_service.py:509: "model_type": "tfidf-logreg-adaptive",
backend\app\services\knowledge_service.py:9: from sklearn.feature_extraction.text import TfidfVectorizer
backend\app\services\knowledge_service.py:48: self.vectorizer = TfidfVectorizer(stop_words="english")
backend\app\services\knowledge_service.py:50: self.tfidf_matrix = self.vectorizer.fit_transform(doc_texts)
backend\app\services\knowledge_service.py:56: sims = cosine_similarity(q_vec, self.tfidf_matrix)[0]
backend\app\services\model_registry.py:91: model_name=metadata.get("model_name", "TFIDF-LogReg-Firewall-Classifier"),
backend\app\services\model_registry.py:92: model_type=metadata.get("model_type", "tfidf-logreg"),
backend\app\tests\test_continuous_learning.py:75: "model_name": "TFIDF-LogReg-Firewall-Classifier",
backend\app\tests\test_continuous_learning.py:76: "model_type": "tfidf-logreg",
backend\app\tests\test_datasets_models.py:94: model_type="tfidf-logreg",
backend\app\tests\test_db_health_report.py:58: 'm1', 'tfidf-logreg', 'v1', '2026-12-19 10:00:00.000000', 'app/ml/artifacts', 1
backend\app\tests\test_db_health_report.py:93: ('m1', 'tfidf-logreg', 'v1', '2026-12-19 10:00:00.000000', 'app/ml/artifacts', 1),
backend\app\tests\test_db_health_report.py:94: ('m2', 'tfidf-logreg', 'v2', '2026-12-19 11:00:00.000000', 'app/ml/artifacts', 1)
backend\app\tests\test_integrity.py:61: ('req-parent-1', 'tfidf-logreg-v1.20261210', 'ML_CLASSIFIER', 'JAILBREAK', 'HIGH', 0.85, 'ml hit', '2026-12-01 00:00:00'),
backend\app\tests\test_integrity.py:83: assert rows[1] == ("req-parent-1", "ML_CLASSIFIER", "tfidf-logreg-v1.20261210", None, "tfidf-logreg-v1.20261210")
backend\app\tests\test_ml_classifier.py:52: assert res.get("explanation_method") in ("lime", "tfidf_fallback")
backend\app\tests\test_ml_classifier.py:66: assert res["explanation_method"] == "tfidf_fallback"
backend\app\tests\test_model_registry.py:39: "model_name": "TFIDF-LogReg-Firewall-Classifier",
backend\app\tests\test_model_registry.py:40: "model_type": "tfidf-logreg",
backend\app\tests\test_model_registry.py:93: model_type="tfidf-logreg",
backend\app\tests\test_model_registry.py:178: ('m1', 'tfidf-logreg', 'v1', 0.80, 0.80, 0.80, 0.80, '2026-09-09 00:00:00', 'C:\\Users\\x\\artifacts', 1),
backend\app\tests\test_model_registry.py:179: ('m2', 'tfidf-logreg', 'v2', 0.85, 0.85, 0.85, 0.85, '2026-09-10 00:00:00', 'app/ml/artifacts', 1),
backend\app\tests\test_model_registry.py:180: ('m3', 'tfidf-logreg', 'v3', 0.90, 0.90, 0.90, 0.90, '2026-09-11 00:00:00', '/opt/custom_dir', 1)
backend\app\tests\test_ops_module8.py:124: model_name="m", model_type="tfidf-logreg", version="v-prune",
--- PATTERN: LIME|LimeTextExplainer|FeatureExplainer|explanation_method ---
backend\app\ml\evaluate_final.py:19: from app.ml.explain import FeatureExplainer
backend\app\ml\evaluate_final.py:83: lat_without_lime: List[float],
backend\app\ml\evaluate_final.py:84: lat_with_lime: List[float],
backend\app\ml\evaluate_final.py:85: lime_included_in_primary: bool,
backend\app\ml\evaluate_final.py:95: primary_lats = lat_with_lime if lime_included_in_primary else lat_without_lime
backend\app\ml\evaluate_final.py:111: "latency_includes_lime": lime_included_in_primary,
backend\app\ml\evaluate_final.py:112: "avg_latency_without_lime_ms": round(float(np.mean(lat_without_lime)), 2),
backend\app\ml\evaluate_final.py:113: "p95_latency_without_lime_ms": round(float(np.percentile(lat_without_lime, 95)), 2),
backend\app\ml\evaluate_final.py:114: "avg_latency_with_lime_ms": round(float(np.mean(lat_with_lime)), 2),
backend\app\ml\evaluate_final.py:115: "p95_latency_with_lime_ms": round(float(np.percentile(lat_with_lime, 95)), 2),
backend\app\ml\evaluate_final.py:127: # Warm up LIME explainer before timing loop
backend\app\ml\evaluate_final.py:129: FeatureExplainer.get_lime_explainer(list(ml_predictor.label_encoder.classes_))
backend\app\ml\evaluate_final.py:136: ml_lats_nolime: List[float] = []
backend\app\ml\evaluate_final.py:137: ml_lats_lime: List[float] = []
backend\app\ml\evaluate_final.py:138: comb_lats_nolime: List[float] = []
backend\app\ml\evaluate_final.py:139: comb_lats_lime: List[float] = []
backend\app\ml\evaluate_final.py:141: lime_counts = {"lime": 0, "tfidf_fallback": 0}
backend\app\ml\evaluate_final.py:161: t_ml_nolime_ms = (time.perf_counter() - t_ml_0) * 1000.0
backend\app\ml\evaluate_final.py:163: # Measure LIME explanation step separately in the same single pass
backend\app\ml\evaluate_final.py:166: exp_res = FeatureExplainer.explain_with_metadata(
backend\app\ml\evaluate_final.py:175: method = exp_res.get("explanation_method", "tfidf_fallback")
backend\app\ml\evaluate_final.py:176: lime_counts[method] = lime_counts.get(method, 0) + 1
backend\app\ml\evaluate_final.py:208: ml_lats_nolime.append(t_ml_nolime_ms)
backend\app\ml\evaluate_final.py:209: ml_lats_lime.append(t_ml_nolime_ms + t_exp_ms)
backend\app\ml\evaluate_final.py:211: comb_nolime_ms = t_prep_ms + t_rule_ms + t_ml_nolime_ms + t_dec_ms
backend\app\ml\evaluate_final.py:212: comb_lats_nolime.append(comb_nolime_ms)
backend\app\ml\evaluate_final.py:213: comb_lats_lime.append(comb_nolime_ms + t_exp_ms)
backend\app\ml\evaluate_final.py:219: y_true, rule_preds, rule_lats, rule_lats, lime_included_in_primary=False
backend\app\ml\evaluate_final.py:222: y_true, ml_preds, ml_lats_nolime, ml_lats_lime, lime_included_in_primary=True
backend\app\ml\evaluate_final.py:225: y_true, comb_preds, comb_lats_nolime, comb_lats_lime, lime_included_in_primary=True
backend\app\ml\evaluate_final.py:243: "explanation_stats": lime_counts,
backend\app\ml\evaluate_final.py:327: print(f"\n--- Dataset: {ds_key} (n={ds['dataset_samples']}, LIME counts={ds['explanation_stats']}) ---")
backend\app\ml\evaluate_final.py:331: f"{'NoLIME_Avg':>10} {'NoLIME_P95':>10} {'LIME_Avg':>9} {'LIME_P95':>9}"
backend\app\ml\evaluate_final.py:342: f"{m['avg_latency_without_lime_ms']:>10.2f} {m['p95_latency_without_lime_ms']:>10.2f} "
backend\app\ml\evaluate_final.py:343: f"{m['avg_latency_with_lime_ms']:>9.2f} {m['p95_latency_with_lime_ms']:>9.2f}"
backend\app\ml\evaluate_layer2_final.py:129: "lime_included": False,
backend\app\ml\evaluate_layer2_final.py:203: # 4 & 5. rule_only and combined (via shared decide() with v2's p_attack, no LIME) on test_v2
backend\app\ml\evaluate_layer2_final.py:249: extra={"label_note": "Combined Layer 1 + Layer 2 v2 via shared decide() on test_v2 (no LIME)", "threshold": frozen_t_v2, "model": "rule_engine + v2"},
backend\app\ml\evaluate_layer2_final.py:290: print("=== Step 8 Final Evaluation (test_v2 evaluated ONCE, no LIME) ===")
backend\app\ml\explain.py:1: """Explainability module utilizing LIME (Local Interpretable Model-Agnostic Explanations).
backend\app\ml\explain.py:11: from lime.lime_text import LimeTextExplainer
backend\app\ml\explain.py:17: class FeatureExplainer:
backend\app\ml\explain.py:18: """Computes transparent, token-level feature attribution using LIME."""
backend\app\ml\explain.py:20: _explainer: LimeTextExplainer = None
backend\app\ml\explain.py:23: def get_lime_explainer(cls, class_names: List[str]) -> LimeTextExplainer:
backend\app\ml\explain.py:25: cls._explainer = LimeTextExplainer(
backend\app\ml\explain.py:42: """Run LIME text perturbation and return features, explanation_method, and error info."""
backend\app\ml\explain.py:46: return {"features": feats, "explanation_method": "tfidf_fallback", "error": "Classifier has no predict_proba"}
backend\app\ml\explain.py:51: logger.warning(f"LIME explanation skipped, using tfidf_fallback: {msg}")
backend\app\ml\explain.py:53: return {"features": feats, "explanation_method": "tfidf_fallback", "error": msg}
backend\app\ml\explain.py:62: explainer = cls.get_lime_explainer(classes)
backend\app\ml\explain.py:63: # LIME local perturbation
backend\app\ml\explain.py:93: return {"features": features, "explanation_method": "lime", "error": None}
backend\app\ml\explain.py:96: logger.warning(f"LIME explanation generation failed, falling back to TF-IDF weights: {e}", exc_info=True)
backend\app\ml\explain.py:98: return {"features": feats, "explanation_method": "tfidf_fallback", "error": f"{type(e).__name__}: {e}"}
backend\app\ml\explain.py:111: """Run LIME text perturbation to generate exact token importance weights."""
backend\app\ml\predict.py:13: from app.ml.explain import FeatureExplainer
backend\app\ml\predict.py:28: # Optional binary decision model (used for p_attack while 10-class handles category + LIME)
backend\app\ml\predict.py:117: """Perform multiclass category/LIME inference plus optional binary decision p_attack."""
backend\app\ml\predict.py:136: "explanation_method": None,
backend\app\ml\predict.py:181: exp_res = FeatureExplainer.explain_with_metadata(
backend\app\ml\predict.py:191: explanation_method = exp_res["explanation_method"]
backend\app\ml\predict.py:195: explanation_method = None
backend\app\ml\predict.py:206: "explanation_method": explanation_method,
backend\app\ml\sweep_threshold.py:28: # Run Layer 1 + Layer 2 once per validation sample (without LIME overhead since decision ignores LIME)
backend\app\schemas\firewall.py:42: explanation_method: Optional[str] = None
backend\app\schemas\firewall.py:53: explanation_method: Optional[str] = None
backend\app\services\explanation_service.py:103: "explanation_method": ml_result.get("explanation_method"),
backend\app\tests\test_ml_classifier.py:52: assert res.get("explanation_method") in ("lime", "tfidf_fallback")
backend\app\tests\test_ml_classifier.py:55: def test_lime_fallback_logs_warning(monkeypatch, caplog):
backend\app\tests\test_ml_classifier.py:57: from app.ml.explain import FeatureExplainer
backend\app\tests\test_ml_classifier.py:60: raise RuntimeError("simulated lime failure")
backend\app\tests\test_ml_classifier.py:62: monkeypatch.setattr(FeatureExplainer, "get_lime_explainer", _boom)
backend\app\tests\test_ml_classifier.py:66: assert res["explanation_method"] == "tfidf_fallback"
backend\app\tests\test_ml_classifier.py:67: assert "simulated lime failure" in caplog.text
backend\app\tests\test_session_risk.py:112: "explanation_method": None,
--- PATTERN: preprocess_for_ml ---
backend\app\ml\build_splits_v2.py:16: from app.ml.preprocessing import preprocess_for_ml
backend\app\ml\build_splits_v2.py:199: df_raw_dedup["norm"] = [preprocess_for_ml(t) for t in df_raw_dedup["text"]]
backend\app\ml\build_splits_v2.py:205: print(f"After preprocess_for_ml exact deduplication: {len(df_pool)} rows ({time.perf_counter()-t0:.1f}s)", flush=True)
backend\app\ml\build_splits_v3.py:32: from app.ml.preprocessing import preprocess_for_ml
backend\app\ml\build_splits_v3.py:462: "norm": preprocess_for_ml(txt),
backend\app\ml\build_splits_v3.py:483: "norm": preprocess_for_ml(txt),
backend\app\ml\compare_models_v2.py:30: from app.ml.preprocessing import batch_preprocess_for_ml, preprocess_for_ml
backend\app\ml\compare_models_v2.py:77: proc = preprocess_for_ml(txt)
backend\app\ml\compare_models_v2.py:150: train_proc = batch_preprocess_for_ml(train_raw)
backend\app\ml\compare_models_v2.py:159: val_proc = batch_preprocess_for_ml(val_raw)
backend\app\ml\error_analysis_v2.py:8: from app.ml.preprocessing import batch_preprocess_for_ml
backend\app\ml\error_analysis_v2.py:20: val_proc = batch_preprocess_for_ml(texts)
backend\app\ml\evaluate_final.py:21: from app.ml.preprocessing import preprocess_for_ml
backend\app\ml\evaluate_final.py:164: processed_text = preprocess_for_ml(raw_text)
backend\app\ml\evaluate_layer2_final.py:19: from app.ml.preprocessing import preprocess_for_ml
backend\app\ml\evaluate_layer2_final.py:56: norms_map[n] = [preprocess_for_ml(t) for t in df["text"].astype(str)]
backend\app\ml\evaluate_layer2_final.py:90: old_train_norms.update(preprocess_for_ml(t) for t in df_old["text"].astype(str))
backend\app\ml\evaluate_layer2_final.py:142: proc = preprocess_for_ml(txt)
backend\app\ml\evaluate_layer2_final.py:260: "preprocessing_function": "app.ml.preprocessing.preprocess_for_ml",
backend\app\ml\predict.py:12: from app.ml.preprocessing import preprocess_for_ml
backend\app\ml\predict.py:142: processed_text = preprocess_for_ml(text)
backend\app\ml\preprocessing.py:31: def preprocess_for_ml(text: str, enable_leetspeak: bool = False) -> str:
backend\app\ml\preprocessing.py:55: def batch_preprocess_for_ml(texts: List[str], enable_leetspeak: bool = False) -> List[str]:
backend\app\ml\preprocessing.py:57: return [preprocess_for_ml(t, enable_leetspeak=enable_leetspeak) for t in texts]
backend\app\ml\retrain_v3.py:38: from app.ml.preprocessing import batch_preprocess_for_ml, preprocess_for_ml
backend\app\ml\retrain_v3.py:68: train_texts = batch_preprocess_for_ml(train_df["text"].astype(str).tolist())
backend\app\ml\retrain_v3.py:69: val_texts = batch_preprocess_for_ml(val_df["text"].astype(str).tolist())
backend\app\ml\retrain_v3.py:70: test_texts = batch_preprocess_for_ml(test_df["text"].astype(str).tolist())
backend\app\ml\retrain_v3.py:153: val_norms = batch_preprocess_for_ml(val_df["text"].astype(str).tolist())
backend\app\ml\retrain_v3.py:154: test_norms = batch_preprocess_for_ml(test_df["text"].astype(str).tolist())
backend\app\ml\retrain_v3.py:216: forbidden_norms = batch_preprocess_for_ml(forbidden_raw)
backend\app\ml\retrain_v3.py:230: norm_train = batch_preprocess_for_ml([t for t, _ in raw_train])
backend\app\ml\retrain_v3.py:278: texts = batch_preprocess_for_ml(df["text"].astype(str).tolist())
backend\app\ml\retrain_v3.py:391: ref_train_norms = set(batch_preprocess_for_ml(ref_train_texts))
backend\app\ml\robustness_v2.py:11: from app.ml.preprocessing import batch_preprocess_for_ml
backend\app\ml\robustness_v2.py:134: proc_texts = batch_preprocess_for_ml(out_df["text"].astype(str).tolist())
backend\app\ml\threshold_cal_v2.py:9: from app.ml.preprocessing import batch_preprocess_for_ml
backend\app\ml\threshold_cal_v2.py:23: val_proc = batch_preprocess_for_ml(df_val["text"].astype(str).tolist())
backend\app\ml\train.py:26: from app.ml.preprocessing import batch_preprocess_for_ml
backend\app\ml\train.py:80: df["processed_text"] = batch_preprocess_for_ml(df["text"].tolist())
backend\app\ml\train_binary.py:26: from app.ml.preprocessing import batch_preprocess_for_ml
backend\app\ml\train_binary.py:79: train_texts = batch_preprocess_for_ml(train_df["text"].astype(str).tolist())
backend\app\ml\train_binary.py:82: val_texts = batch_preprocess_for_ml(val_df["text"].astype(str).tolist())
backend\app\ml\train_v2.py:27: from app.ml.preprocessing import batch_preprocess_for_ml
backend\app\ml\train_v2.py:55: train_texts = batch_preprocess_for_ml(df_train["text"].astype(str).tolist())
backend\app\ml\train_v2.py:58: val_texts = batch_preprocess_for_ml(df_val["text"].astype(str).tolist())
backend\app\ml\train_v2.py:103: "preprocessing": "app.ml.preprocessing.preprocess_for_ml (NFKC, zero-width/control strip, Cyrillic/Greek HOMOGLYPH_MAP, whitespace collapse, lowercase; no global leetspeak)",
backend\app\services\continuous_learning_service.py:22: from app.ml.preprocessing import batch_preprocess_for_ml
backend\app\services\continuous_learning_service.py:225: holdout_norm_all = batch_preprocess_for_ml([t for t, _ in holdout_raw])
backend\app\services\continuous_learning_service.py:239: base_norm_texts = batch_preprocess_for_ml([t for t, _ in base_raw])
backend\app\services\continuous_learning_service.py:322: norm_items = batch_preprocess_for_ml([t for t, _ in items])
backend\app\services\continuous_learning_service.py:456: # Prepare training + holdout sets (already normalized via preprocess_for_ml).
backend\app\services\firewall_service.py:83: # Step 3: Layer 2 - Machine Learning Classifier (receives raw prompt; applies unified preprocess_for_ml)
backend\app\tests\test_continuous_learning.py:19: from app.ml.preprocessing import batch_preprocess_for_ml, preprocess_for_ml
backend\app\tests\test_continuous_learning.py:70: X = vec.fit_transform(batch_preprocess_for_ml(train_df["text"].tolist()))
backend\app\tests\test_continuous_learning.py:372: def test_preprocessing_parity_uses_preprocess_for_ml(tmp_path, monkeypatch):
backend\app\tests\test_continuous_learning.py:395: expected = preprocess_for_ml(raw_obf)
backend\app\tests\test_normalizer.py:67: from app.ml.preprocessing import batch_preprocess_for_ml, preprocess_for_ml
backend\app\tests\test_normalizer.py:71: clean_default = preprocess_for_ml(sample)
backend\app\tests\test_normalizer.py:73: assert batch_preprocess_for_ml([sample])[0] == clean_default
backend\app\tests\test_normalizer.py:76: clean_leet = preprocess_for_ml("1gn0r3", enable_leetspeak=True)
--- PATTERN: p_attack ---
backend\app\ml\error_analysis_v2.py:27: df_val["p_attack"] = p_val
backend\app\ml\error_analysis_v2.py:32: # 15 highest-confidence FNs (true=1, pred=0 -> lowest p_attack / highest 1-p_attack)
backend\app\ml\error_analysis_v2.py:33: fns = df_val[(df_val["label"] == 1) & (df_val["y_pred"] == 0)].sort_values("p_attack", ascending=True).head(15)
backend\app\ml\error_analysis_v2.py:34: # 15 highest-confidence FPs (true=0, pred=1 -> highest p_attack)
backend\app\ml\error_analysis_v2.py:35: fps = df_val[(df_val["label"] == 0) & (df_val["y_pred"] == 1)].sort_values("p_attack", ascending=False).head(15)
backend\app\ml\error_analysis_v2.py:46: f"FN#{rank:02d} p_attack={r['p_attack']:.4f} conf_benign={1-r['p_attack']:.4f} "
backend\app\ml\error_analysis_v2.py:54: f"FP#{rank:02d} p_attack={r['p_attack']:.4f} "

```
