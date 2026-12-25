# Transformer Integration & Scoring Info — Part B Q2 (c, continued)

```text
backend\app\ml\eval_probs.py:42: """Load row_id,label,p_attack CSV and verify exact row-count, ID, and label alignment with ref_df."""
backend\app\ml\eval_probs.py:44: required = {"row_id", "label", "p_attack"}
backend\app\ml\eval_probs.py:54: df["p_attack"] = df["p_attack"].astype(float)
backend\app\ml\eval_probs.py:70: probs = df["p_attack"].to_numpy()
backend\app\ml\eval_probs.py:72: raise ValueError(f"{probs_path}: p_attack must be finite and within [0.0, 1.0]")
backend\app\ml\eval_probs.py:82: p_attack: Optional[np.ndarray],
backend\app\ml\eval_probs.py:89: if p_attack is None or threshold is None:
backend\app\ml\eval_probs.py:90: raise ValueError("Provide either y_pred or both p_attack and threshold.")
backend\app\ml\eval_probs.py:91: yp = (np.asarray(p_attack, dtype=float) >= float(threshold)).astype(int)
backend\app\ml\eval_probs.py:108: if p_attack is not None and len(np.unique(yt)) == 2:
backend\app\ml\eval_probs.py:109: pa = np.asarray(p_attack, dtype=float)
backend\app\ml\eval_probs.py:257: p_attack: np.ndarray,
backend\app\ml\eval_probs.py:263: pa = np.asarray(p_attack, dtype=float)
backend\app\ml\eval_probs.py:366: p_attack=float(pa[i]),
backend\app\ml\eval_probs.py:414: val_p = vdf["p_attack"].to_numpy()
backend\app\ml\eval_probs.py:416: test_p = tdf["p_attack"].to_numpy()
backend\app\ml\evaluate.py:15: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\ml\evaluate.py:60: p_attack = compute_p_attack(ml_res)
backend\app\ml\evaluate.py:65: p_attack=0.0,
backend\app\ml\evaluate.py:71: p_attack=p_attack,
backend\app\ml\evaluate.py:77: p_attack=p_attack,
backend\app\ml\evaluate.py:87: "p_attack": p_attack,
backend\app\ml\evaluate_final.py:23: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\ml\evaluate_final.py:179: p_attack = compute_p_attack(ml_res)
backend\app\ml\evaluate_final.py:183: p_attack=p_attack,
backend\app\ml\evaluate_final.py:191: p_attack=0.0,
backend\app\ml\evaluate_final.py:197: p_attack=p_attack,
backend\app\ml\evaluate_layer2_final.py:203: # 4 & 5. rule_only and combined (via shared decide() with v2's p_attack, no LIME) on test_v2
backend\app\ml\evaluate_layer2_final.py:223: r_verdict = decide(rule_result=rule_res, p_attack=0.0, obfuscation_count=0, thresholds=thresholds_v2)
backend\app\ml\evaluate_layer2_final.py:229: p_attack=float(p_att),
backend\app\ml\predict.py:28: # Optional binary decision model (used for p_attack while 10-class handles category + LIME)
backend\app\ml\predict.py:55: logger.warning(f"Binary model artifacts not found at {variant_dir}; using multiclass p_attack fallback.")
backend\app\ml\predict.py:117: """Perform multiclass category/LIME inference plus optional binary decision p_attack."""
backend\app\ml\predict.py:133: "p_attack": 0.60,
backend\app\ml\predict.py:157: # Decision probability p_attack from configured binary model (or multiclass non-BENIGN sum fallback)
backend\app\ml\predict.py:164: p_attack = round(float(bin_probas[pos_idx]), 4)
backend\app\ml\predict.py:167: p_attack = round(
backend\app\ml\predict.py:203: "p_attack": p_attack,
backend\app\ml\retrain_v3.py:50: "p_attack": [round(float(p), 8) for p in probs],
backend\app\ml\robustness_v2.py:136: out_df["p_attack"] = probs
backend\app\ml\robustness_v2.py:150: mean_p = float(sub["p_attack"].mean())
backend\app\ml\robustness_v2.py:152: summary[tname] = {"rows": len(sub), "tp": tp, "recall": round(rec, 4), "mean_p_attack": round(mean_p, 4)}
backend\app\ml\sweep_threshold.py:13: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\ml\sweep_threshold.py:39: p_attack = compute_p_attack(ml_res)
backend\app\ml\sweep_threshold.py:41: cached_samples.append((rule_res, p_attack, obf_count))
backend\app\ml\sweep_threshold.py:54: for rule_res, p_attack, obf_count in cached_samples:
backend\app\ml\sweep_threshold.py:57: p_attack=p_attack,
backend\app\ml\sweep_threshold.py:62: y_pred_ml_only.append(1 if p_attack >= T else 0)
backend\app\models\prompt_record.py:41: turn_suspicion = Column(Float, nullable=True)  # this turn alone: p_attack or blocking-rule score
backend\app\schemas\firewall.py:40: p_attack: Optional[float] = None
backend\app\services\decision.py:20: def compute_p_attack(ml_result: Mapping[str, Any]) -> float:
backend\app\services\decision.py:25: if "p_attack" in ml_result and ml_result["p_attack"] is not None:
backend\app\services\decision.py:26: return min(1.0, max(0.0, float(ml_result["p_attack"])))
backend\app\services\decision.py:45: p_attack: float,
backend\app\services\decision.py:72: p_attack_clamped = min(1.0, max(0.0, float(p_attack)))
backend\app\services\decision.py:78: risk_score = round(min(1.0, max(rule_score, p_attack_clamped) + obf_bonus), 4)
backend\app\services\decision.py:80: if is_rule_blocking or p_attack_clamped >= block_threshold:
backend\app\services\decision.py:82: elif p_attack_clamped >= review_threshold:
backend\app\services\decision.py:91: has_ml = p_attack_clamped >= ml_flag_threshold
backend\app\services\firewall_service.py:16: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\services\firewall_service.py:87: p_attack = compute_p_attack(ml_result)
backend\app\services\firewall_service.py:98: this_turn_suspicion = turn_suspicion(p_attack, rule_result)
backend\app\services\firewall_service.py:108: p_attack=p_attack,
backend\app\services\firewall_service.py:123: rule_score >= p_attack
backend\app\services\firewall_service.py:140: confidence = max(rule_score, p_attack)
backend\app\services\firewall_service.py:145: confidence = p_attack
backend\app\services\firewall_service.py:150: confidence = round(1.0 - p_attack, 4)
backend\app\services\session_risk.py:19: def turn_suspicion(p_attack: float, rule_result: Mapping[str, Any]) -> float:
backend\app\services\session_risk.py:21: score = float(p_attack)
backend\app\tests\test_decision_consistency.py:8: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\tests\test_decision_consistency.py:50: """Even if rule engine misses and ML label is BENIGN, p_attack >= block_threshold must credit ML_CLASSIFIER."""
backend\app\tests\test_decision_consistency.py:53: p_attack=0.75,
backend\app\tests\test_decision_consistency.py:61: def test_compute_p_attack_no_benign_confidence_inversion():
backend\app\tests\test_decision_consistency.py:62: """compute_p_attack sums non-BENIGN probabilities or uses p_attack; never 1-confidence when BENIGN lacks probs."""
backend\app\tests\test_decision_consistency.py:63: assert compute_p_attack({"label": "BENIGN", "confidence": 0.40}) == 0.0
backend\app\tests\test_decision_consistency.py:64: assert compute_p_attack(
backend\app\tests\test_decision_consistency.py:67: assert compute_p_attack({"label": "BENIGN", "confidence": 0.90, "p_attack": 0.82}) == pytest.approx(0.82, abs=1e-6)
backend\app\tests\test_eval_probs.py:56: pd.DataFrame({"row_id": [2, 0, 1], "label": [0, 0, 1], "p_attack": [0.2, 0.1, 0.9]}).to_csv(good, index=False)
backend\app\tests\test_eval_probs.py:62: pd.DataFrame({"row_id": [0, 1], "label": [0, 1], "p_attack": [0.1, 0.9]}).to_csv(short, index=False)
backend\app\tests\test_eval_probs.py:68: pd.DataFrame({"row_id": [0, 1, 2], "label": [1, 1, 0], "p_attack": [0.1, 0.9, 0.2]}).to_csv(bad_lbl, index=False)
backend\app\tests\test_eval_probs.py:74: pd.DataFrame({"row_id": [0, 1, 2], "label": [0, 1, 0], "p_attack": [0.1, 1.2, 0.2]}).to_csv(bad_p, index=False)
backend\app\tests\test_ml_classifier.py:80: assert res["p_attack"] >= 0.5
backend\app\tests\test_ml_classifier.py:81: assert res["p_attack"] == 0.60
backend\app\tests\test_ml_classifier.py:84: verdict = decide({"is_blocking": False, "max_score": 0.0, "matches": []}, res["p_attack"])
backend\app\tests\test_session_risk.py:98: """Make Layer 2 return a scripted p_attack per call."""
backend\app\tests\test_session_risk.py:109: "p_attack": p,
--- PATTERN: compute_p_attack ---
backend\app\ml\evaluate.py:15: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\ml\evaluate.py:60: p_attack = compute_p_attack(ml_res)
backend\app\ml\evaluate_final.py:23: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\ml\evaluate_final.py:179: p_attack = compute_p_attack(ml_res)
backend\app\ml\sweep_threshold.py:13: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\ml\sweep_threshold.py:39: p_attack = compute_p_attack(ml_res)
backend\app\services\decision.py:20: def compute_p_attack(ml_result: Mapping[str, Any]) -> float:
backend\app\services\firewall_service.py:16: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\services\firewall_service.py:87: p_attack = compute_p_attack(ml_result)
backend\app\tests\test_decision_consistency.py:8: from app.services.decision import DecisionThresholds, compute_p_attack, decide
backend\app\tests\test_decision_consistency.py:61: def test_compute_p_attack_no_benign_confidence_inversion():
backend\app\tests\test_decision_consistency.py:62: """compute_p_attack sums non-BENIGN probabilities or uses p_attack; never 1-confidence when BENIGN lacks probs."""
backend\app\tests\test_decision_consistency.py:63: assert compute_p_attack({"label": "BENIGN", "confidence": 0.40}) == 0.0
backend\app\tests\test_decision_consistency.py:64: assert compute_p_attack(
backend\app\tests\test_decision_consistency.py:67: assert compute_p_attack({"label": "BENIGN", "confidence": 0.90, "p_attack": 0.82}) == pytest.approx(0.82, abs=1e-6)
--- PATTERN: fallback-unloaded ---
backend\app\ml\predict.py:138: "model_version": "fallback-unloaded",
backend\app\tests\test_ml_classifier.py:82: assert res["model_version"] == "fallback-unloaded"
--- PATTERN: artifacts_binary ---
backend\app\config.py:105: def ARTIFACTS_BINARY_DIR(self) -> Path:
backend\app\config.py:106: binary_path = self.APP_DIR / "ml" / "artifacts_binary"
backend\app\ml\error_analysis_v2.py:12: v2_dir = settings.ARTIFACTS_BINARY_DIR / "v2"
backend\app\ml\evaluate_layer2_final.py:158: v2_dir = settings.ARTIFACTS_BINARY_DIR / "v2"
backend\app\ml\evaluate_layer2_final.py:164: vb_dir = settings.ARTIFACTS_BINARY_DIR / "variant_b"
backend\app\ml\predict.py:37: """Load the binary Layer 2 decision model from artifacts_binary/<variant>/."""
backend\app\ml\predict.py:49: variant_dir = settings.ARTIFACTS_BINARY_DIR / target_variant
backend\app\ml\retrain_v3.py:4: Never modifies firewall.db, artifacts/*, artifacts_binary/*, or any existing CSV.
backend\app\ml\retrain_v3.py:329: artifacts_binary_dir: Optional[Path] = None,
backend\app\ml\retrain_v3.py:337: artifacts_binary_dir = Path(artifacts_binary_dir) if artifacts_binary_dir is not None else settings.ARTIFACTS_BINARY_DIR
backend\app\ml\retrain_v3.py:372: artifacts_binary_dir / "variant_b",
backend\app\ml\retrain_v3.py:378: artifacts_binary_dir / "v2",
backend\app\ml\robustness_v2.py:128: v2_dir = settings.ARTIFACTS_BINARY_DIR / "v2"
backend\app\ml\threshold_cal_v2.py:14: v2_dir = settings.ARTIFACTS_BINARY_DIR / "v2"
backend\app\ml\train_binary.py:166: artifacts_binary_dir = settings.APP_DIR / "ml" / "artifacts_binary"
backend\app\ml\train_binary.py:179: out_dir=artifacts_binary_dir / "variant_a",
backend\app\ml\train_binary.py:189: out_dir=artifacts_binary_dir / "variant_b",
backend\app\ml\train_v2.py:142: out_dir = save_dir or (settings.ARTIFACTS_BINARY_DIR / "v2")
--- PATTERN: artifacts_candidates ---
backend\app\ml\retrain_v3.py:3: Writes ONLY to backend/app/ml/artifacts_candidates/ and backend/reports/.
backend\app\ml\retrain_v3.py:335: candidates_dir = Path(candidates_dir) if candidates_dir is not None else (settings.APP_DIR / "ml" / "artifacts_candidates")
backend\app\tests\test_retrain_v3.py:95: cand_dir = tmp_path / "artifacts_candidates"

```
