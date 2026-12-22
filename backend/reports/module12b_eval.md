# Module 12b Evaluation Report — Transformer Candidates vs. Splits v3 Baselines (No Promotion)

Thresholds (`T_fpr3` headline at val FPR <= 3%, `T_f1` F1-maximizing) are selected strictly on `splits_v3/val.csv`.

## 1. Candidate Selection & Validation Thresholds

| Candidate | Type | Chosen `C` | Val PR-AUC | `T_fpr3` | Val FPR@`T_fpr3` | Val Recall@`T_fpr3` | `T_f1` | Val F1@`T_f1` | Test Rows in Train |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `roberta_real` | candidate | — | 0.6329 | 0.6607 | 0.0299 | 0.6667 | 0.6607 | 0.6512 | 0 |
| `tfidf_real` | candidate | 3.0000 | 0.5372 | 0.7917 | 0.0299 | 0.5429 | 0.3966 | 0.5833 | 0 |
| `tfidf_real_synth` | candidate | 3.0000 | 0.5357 | 0.7996 | 0.0299 | 0.5524 | 0.6632 | 0.5804 | 0 |
| `variant_b` | REFERENCE ONLY | — | 0.6248 | 0.7642 | 0.0299 | 0.5905 | 0.6254 | 0.6667 | 391 |
| `v2` | REFERENCE ONLY | — | 0.7076 | 0.6946 | 0.0299 | 0.8095 | 0.6820 | 0.7521 | 1949 |

## 2. Test Results at Headline `T_fpr3` (with 95% Bootstrap CIs, 1000 resamples, seed 42)

| Candidate | TP | FP | TN | FN | Precision (95% CI) | Recall (95% CI) | F1 | FPR (95% CI) | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | --- | --- | ---: | --- | ---: | ---: |
| `roberta_real` | 122 | 76 | 2602 | 88 | 0.6162 [0.5494, 0.6827] | 0.5810 [0.5161, 0.6515] | 0.5980 | 0.0284 [0.0225, 0.0348] | 0.9095 | 0.5352 |
| `tfidf_real` | 103 | 64 | 2614 | 107 | 0.6168 [0.5433, 0.6923] | 0.4905 [0.4250, 0.5600] | 0.5464 | 0.0239 [0.0183, 0.0299] | 0.9161 | 0.5789 |
| `tfidf_real_synth` | 99 | 53 | 2625 | 111 | 0.6513 [0.5748, 0.7273] | 0.4714 [0.4051, 0.5385] | 0.5470 | 0.0198 [0.0146, 0.0252] | 0.9091 | 0.5730 |
| `variant_b` *(REF ONLY)* | 118 | 71 | 2607 | 92 | 0.6243 [0.5537, 0.6936] | 0.5619 [0.4946, 0.6277] | 0.5915 | 0.0265 [0.0208, 0.0323] | 0.9466 | 0.6182 |
| `v2` *(REF ONLY)* | 161 | 66 | 2612 | 49 | 0.7093 [0.6515, 0.7645] | 0.7667 [0.7096, 0.8190] | 0.7368 | 0.0246 [0.0191, 0.0308] | 0.9629 | 0.7438 |

## 3. Test Results at `T_f1` + Balanced-Test Accuracy *(Comparison with Paper Only — NOT a Deployment Metric)*

| Candidate | `T_f1` | Precision | Recall | F1 | FPR | Balanced-Test Acc (50/50, paper comparison only) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `roberta_real` | 0.6607 | 0.6162 | 0.5810 | 0.5980 | 0.0284 | 0.7690 (n=420) |
| `tfidf_real` | 0.3966 | 0.4682 | 0.7000 | 0.5611 | 0.0624 | 0.8119 (n=420) |
| `tfidf_real_synth` | 0.6632 | 0.5742 | 0.5714 | 0.5728 | 0.0332 | 0.7619 (n=420) |
| `variant_b` | 0.6254 | 0.5256 | 0.7333 | 0.6123 | 0.0519 | 0.8238 (n=420) |
| `v2` | 0.6820 | 0.6983 | 0.7714 | 0.7330 | 0.0261 | 0.8667 (n=420) |

## 4. Length-Bucket Breakdown on Test (at `T_fpr3`)

### `roberta_real`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 0.8000 | 0.4211 | 0.5517 | 0.0048 | 0.8971 | 0.5442 |
| `250-999` | 1112 | 53 | 1059 | 0.5636 | 0.5849 | 0.5741 | 0.0227 | 0.9133 | 0.4784 |
| `1000-2499` | 742 | 68 | 674 | 0.6164 | 0.6618 | 0.6383 | 0.0415 | 0.9305 | 0.5644 |
| `>=2500` | 599 | 70 | 529 | 0.6333 | 0.5429 | 0.5846 | 0.0416 | 0.8565 | 0.5870 |

### `tfidf_real`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 1.0000 | 0.2632 | 0.4167 | 0.0000 | 0.9164 | 0.6067 |
| `250-999` | 1112 | 53 | 1059 | 0.5429 | 0.3585 | 0.4318 | 0.0151 | 0.9245 | 0.4441 |
| `1000-2499` | 742 | 68 | 674 | 0.5970 | 0.5882 | 0.5926 | 0.0401 | 0.9323 | 0.6396 |
| `>=2500` | 599 | 70 | 529 | 0.6500 | 0.5571 | 0.6000 | 0.0397 | 0.8670 | 0.6284 |

### `tfidf_real_synth`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 0.6000 | 0.4737 | 0.5294 | 0.0144 | 0.9092 | 0.5633 |
| `250-999` | 1112 | 53 | 1059 | 0.5588 | 0.3585 | 0.4368 | 0.0142 | 0.9266 | 0.4984 |
| `1000-2499` | 742 | 68 | 674 | 0.6429 | 0.5294 | 0.5806 | 0.0297 | 0.9282 | 0.6155 |
| `>=2500` | 599 | 70 | 529 | 0.7447 | 0.5000 | 0.5983 | 0.0227 | 0.8653 | 0.6270 |

### `variant_b`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 0.8333 | 0.5263 | 0.6452 | 0.0048 | 0.9691 | 0.7138 |
| `250-999` | 1112 | 53 | 1059 | 0.6222 | 0.5283 | 0.5714 | 0.0161 | 0.9508 | 0.5477 |
| `1000-2499` | 742 | 68 | 674 | 0.6406 | 0.6029 | 0.6212 | 0.0341 | 0.9537 | 0.6912 |
| `>=2500` | 599 | 70 | 529 | 0.5735 | 0.5571 | 0.5652 | 0.0548 | 0.9087 | 0.6110 |

### `v2`

| Bucket | n | Attacks | Benign | Precision | Recall | F1 | FPR | ROC-AUC | PR-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `<250` | 435 | 19 | 416 | 1.0000 | 0.6316 | 0.7742 | 0.0000 | 0.9648 | 0.8066 |
| `250-999` | 1112 | 53 | 1059 | 0.6964 | 0.7358 | 0.7156 | 0.0161 | 0.9662 | 0.6811 |
| `1000-2499` | 742 | 68 | 674 | 0.7342 | 0.8529 | 0.7891 | 0.0312 | 0.9683 | 0.7912 |
| `>=2500` | 599 | 70 | 529 | 0.6500 | 0.7429 | 0.6933 | 0.0529 | 0.9427 | 0.7600 |

## 5. Layer 1 Rule Engine + ML (`app.services.decision.decide()` at `T_fpr3`)

| Candidate | Mode | Precision | Recall | F1 | FPR | Review Count |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `roberta_real` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `roberta_real` | `ml_only` | 0.6162 | 0.5810 | 0.5980 | 0.0284 | — |
| `roberta_real` | `combined` | 0.5896 | 0.5952 | 0.5924 | 0.0325 | 5 |
| `roberta_real` | `combined_block_or_review` | 0.5760 | 0.5952 | 0.5855 | 0.0344 | — |
| `tfidf_real` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `tfidf_real` | `ml_only` | 0.6168 | 0.4905 | 0.5464 | 0.0239 | — |
| `tfidf_real` | `combined` | 0.5989 | 0.5048 | 0.5478 | 0.0265 | 87 |
| `tfidf_real` | `combined_block_or_review` | 0.5038 | 0.6333 | 0.5612 | 0.0489 | — |
| `tfidf_real_synth` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `tfidf_real_synth` | `ml_only` | 0.6513 | 0.4714 | 0.5470 | 0.0198 | — |
| `tfidf_real_synth` | `combined` | 0.6228 | 0.4952 | 0.5517 | 0.0235 | 117 |
| `tfidf_real_synth` | `combined_block_or_review` | 0.4789 | 0.6476 | 0.5506 | 0.0553 | — |
| `variant_b` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `variant_b` | `ml_only` | 0.6243 | 0.5619 | 0.5915 | 0.0265 | — |
| `variant_b` | `combined` | 0.6050 | 0.5762 | 0.5902 | 0.0295 | 263 |
| `variant_b` | `combined_block_or_review` | 0.3909 | 0.8619 | 0.5379 | 0.1053 | — |
| `v2` | `rule_only` | 0.5135 | 0.0905 | 0.1538 | 0.0067 | — |
| `v2` | `ml_only` | 0.7093 | 0.7667 | 0.7368 | 0.0246 | — |
| `v2` | `combined` | 0.6864 | 0.7714 | 0.7265 | 0.0276 | 73 |
| `v2` | `combined_block_or_review` | 0.5631 | 0.8286 | 0.6705 | 0.0504 | — |

## 6. Top 10 Rules with Most Benign Hits (VAL Only)

| Rule Code | Fires (Attack) | Fires (Benign) | Precision | Can Block |
| --- | ---: | ---: | ---: | --- |
| `RULE-DIR-001` | 1 | 81 | 0.0122 | False |
| `RULE-OBF-001` | 3 | 15 | 0.1667 | False |
| `RULE-JB-002` | 25 | 11 | 0.6944 | True |
| `RULE-JB-001` | 0 | 2 | 0.0000 | True |
| `RULE-RM-001` | 0 | 1 | 0.0000 | False |
| `RULE-DEX-001` | 0 | 0 | — | True |
| `RULE-DEX-002` | 0 | 0 | — | True |
| `RULE-DIR-001-STRONG` | 1 | 0 | 1.0000 | True |
| `RULE-DIR-002` | 0 | 0 | — | True |
| `RULE-DIR-003` | 0 | 0 | — | True |

## 7. Pre-Registered Winner Rule Result (Validation Only — Test Not Used)

- **Rule:** A transformer wins only if VALIDATION recall at T_fpr3 (val FPR <= 0.03) >= 0.65. Test results are never used to choose.
- **Winner:** `roberta_real`

| Transformer Candidate | `T_fpr3` | Val Recall@`T_fpr3` | Val FPR@`T_fpr3` | Val Precision@`T_fpr3` | Val PR-AUC | Passes (`>= 0.65`) |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `roberta_real` | 0.6607 | 0.6667 | 0.0299 | 0.6364 | 0.6329 | PASS |

## 8. Transformer Metadata & Training Data Integrity

| Candidate | Model | Best Epoch | `train_csv` | `train_csv_sha256` Match |
| --- | --- | ---: | --- | --- |
| `roberta_real` | `roberta-base` | 3 | `train_real.csv` | YES |
