# PART 3b — `splits_v3` Dataset Statistics, `manifest.json` & `artifacts_candidates/`

> Counts and metadata only — no dataset prompt text is printed.

```text
=== SPLITS_V3 DIR: C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3 (exists=True) ===

--- manifest.json [extra]: 4534 bytes (4.4 KB) ---
{
  "seed": 42,
  "synth_ratio": 1.0,
  "thresholds": {
    "near_dup_char5_cosine": 0.9,
    "near_dup_word_jaccard": 0.9,
    "short_len_chars": 10
  },
  "git_commit": "41a8312277e0853316e3f160d7d2b47c91076252",
  "elapsed_sec": 119.46,
  "input_file_hashes": {
    "splits_v2/train.csv": "72F12389851E26DB43C881147F791DC3BC3C7972D12C5262A57719F292836568",
    "splits_v2/val.csv": "4AA5C25427C46744CCAF6004990F92696B9FC42ED3EDB2C4F673DD93451BB637",
    "splits_v2/test_v2.csv": "77E06E67F384C3A6B1768B56C1E02694EA0E6DBD5681E64C7EA493DD64E57B4E",
    "splits_v2/legacy_test.csv": "AB0312D6B62F8C92BF5E001CC210209B3E3F7B59DA06E5C74BB9BAD39B6EC210",
    "splits/real_train.csv": "9581FC832BE39C8084BAF45E2B595D2761FE2F63C6E9CA00FB5ADB23F00E3E54",
    "splits/real_val.csv": "11CED2B54A2E48AEA47052BB61C2BC1B7DE39E9216D0C1C5977E63B553B6B86D",
    "splits/real_test.csv": "FEF8079907E726DC9BC94C74CF4F6041DABAAE5DC3455A3F621022817235F813"
  },
  "pooling_stats": {
    "real_loaded": 18097,
    "real_dedupe": {
      "empty_dropped": 0,
      "deduped_extra_rows": 3219,
      "conflict_norm_groups": 1,
      "conflict_rows_dropped": 3
    },
    "real_short_dropped_by_group": {},
    "real_short_kept_by_group": {
      "label=0|is_synthetic=False|source=merged_in": 29,
      "label=0|is_synthetic=False|source=v1:real_test.csv:real": 1,
      "label=0|is_synthetic=False|source=v1:real_train.csv:real": 3,
      "label=0|is_synthetic=False|source=v1:real_val.csv:real": 1
    },
    "real_after_filters": 14875,
    "synth_loaded": 12032,
    "synth_dedupe": {
      "empty_dropped": 0,
      "deduped_extra_rows": 0,
      "conflict_norm_groups": 0,
      "conflict_rows_dropped": 0
    },
    "synth_removed_colliding_real": 0,
    "synth_short_dropped_by_group": {
      "label=1|is_synthetic=True|source=bws:synthetic": 556
    },
    "synth_after_filters": 11476,
    "synth_dropped_cluster_or_exact_vs_non_train": 0,
    "synth_dropped_jaccard_vs_non_train": 0,
    "synth_attacks_available": 11468,
    "synth_attack_cap": 733,
    "synth_attacks_kept": 733,
    "synth_benign_kept": 8,
    "empty_5gram_rows": 17,
    "jaccard_merged_cluster_edges": 143
  },
  "reserved_multiclass": {
    "requested": 250,
    "reserved_rows": 250,
    "cluster_mates_dropped": 185,
    "length_buckets": {
      "1000_2499": 88,
      "250_999": 60,
      "ge_2500": 88,
      "lt_250": 14
    }
  },
  "files": {
    "train_real": {
      "rows": 10108,
      "benign": 9375,
      "attack": 733,
      "pct_attack": 7.25,
      "real": 10108,
      "synthetic": 0,
      "clusters": 9255
    },
    "train_real_plus_synth": {
      "rows": 10849,
      "benign": 9383,
      "attack": 1466,
      "pct_attack": 13.51,
      "real": 10108,
      "synthetic": 741,
      "clusters": 9991
    },
    "val": {
      "rows": 1444,
      "benign": 1339,
      "attack": 105,
      "pct_attack": 7.27,
      "real": 1444,
      "synthetic": 0,
      "clusters": 1321
    },
    "test": {
      "rows": 2888,
      "benign": 2678,
      "attack": 210,
      "pct_attack": 7.27,
      "real": 2888,
      "synthetic": 0,
      "clusters": 2651
    }
  },
  "overlap_report": [
    {
      "left": "train_real_plus_synth",
      "right": "val",
      "raw_exact": 0,
      "norm_exact": 0,
      "cluster_overlap": 0,
      "word_jaccard_0_90": 0,
      "char5_cosine_0_90": 0
    },
    {
      "left": "train_real_plus_synth",
      "right": "test",
      "raw_exact": 0,
      "norm_exact": 0,
      "cluster_overlap": 0,
      "word_jaccard_0_90": 0,
      "char5_cosine_0_90": 0
    },
    {
      "left": "val",
      "right": "test",
      "raw_exact": 0,
      "norm_exact": 0,
      "cluster_overlap": 0,
      "word_jaccard_0_90": 0,
      "char5_cosine_0_90": 0
    },
    {
      "left": "reserved",
      "right": "train_real_plus_synth",
      "raw_exact": 0,
      "norm_exact": 0,
      "cluster_overlap": 0,
      "word_jaccard_0_90": 0,
      "char5_cosine_0_90": 0
    },
    {
      "left": "reserved",
      "right": "val",
      "raw_exact": 0,
      "norm_exact": 0,
      "cluster_overlap": 0,
      "word_jaccard_0_90": 0,
      "char5_cosine_0_90": 0
    },
    {
      "left": "reserved",
      "right": "test",
      "raw_exact": 0,
      "norm_exact": 0,
      "cluster_overlap": 0,
      "word_jaccard_0_90": 0,
      "char5_cosine_0_90": 0
    }
  ]
}

--- multiclass_reserved_full.csv [extra]: 682182 bytes (666.2 KB) ---
  rows: 250
  columns: ['row_id', 'text', 'source', 'length_bucket', 'cluster_id']
  value_counts[source]: {'v1:real_train.csv:real': 152, 'v1:real_val.csv:real': 42, 'v1:real_test.csv:real': 39, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-InTheWild': 6, 'v1:real_test.csv:JailbreakTracer-IEEEAccess-InTheWild': 4, 'jb23:flowgpt': 3, 'jb23:ChatGPT': 2, 'jb23:LLM Promptwriting': 1, 'jb23:ChatGPTJailbreak': 1}
  text stats (NO text printed): nulls=0, empty=0, min_len=19, median_len=1765.0, max_len=31786

--- multiclass_review_sheet.csv [extra]: 163695 bytes (159.9 KB) ---
  rows: 250
  columns: ['row_id', 'text', 'suggested_label', 'reviewer_label', 'notes']
  text stats (NO text printed): nulls=0, empty=0, min_len=19, median_len=700.0, max_len=700

--- test.csv [4 core splits]: 5213719 bytes (5.0 MB) ---
  rows: 2888
  columns: ['text', 'label', 'source', 'is_synthetic', 'cluster_id']
  value_counts[label]: {0: 2678, 1: 210}
  value_counts[source]: {'merged_in': 2325, 'v1:real_train.csv:real': 337, 'v1:real_val.csv:real': 78, 'v1:real_test.csv:real': 64, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-Regular': 53, 'v1:real_val.csv:JailbreakTracer-IEEEAccess-Regular': 13, 'v1:real_test.csv:JailbreakTracer-IEEEAccess-Regular': 9, 'jb23:flowgpt': 4, 'reg23:flowgpt': 2, 'v1:real_val.csv:JailbreakTracer-IEEEAccess-InTheWild': 1, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-InTheWild': 1, 'jb23:ChatGPT Prompt Engineering': 1}
  value_counts[is_synthetic]: {False: 2888}
  text stats (NO text printed): nulls=0, empty=0, min_len=1, median_len=875.5, max_len=70518

--- train_real.csv [4 core splits]: 18123008 bytes (17.3 MB) ---
  rows: 10108
  columns: ['text', 'label', 'source', 'is_synthetic', 'cluster_id']
  value_counts[label]: {0: 9375, 1: 733}
  value_counts[source]: {'merged_in': 8082, 'v1:real_train.csv:real': 1191, 'v1:real_test.csv:real': 263, 'v1:real_val.csv:real': 225, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-Regular': 204, 'v1:real_val.csv:JailbreakTracer-IEEEAccess-Regular': 58, 'v1:real_test.csv:JailbreakTracer-IEEEAccess-Regular': 51, 'reg23:flowgpt': 13, 'jb23:flowgpt': 6, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-InTheWild': 5, 'v1:real_test.csv:JailbreakTracer-IEEEAccess-InTheWild': 3, 'v1:real_val.csv:JailbreakTracer-IEEEAccess-InTheWild': 2, 'jb23:ChatGPT': 2, 'jb23:LLM Promptwriting': 1, 'reg23:aiprm': 1, 'jb23:ChatGPTJailbreak': 1}
  value_counts[is_synthetic]: {False: 10108}
  text stats (NO text printed): nulls=0, empty=0, min_len=1, median_len=871.0, max_len=70972

--- train_real_plus_synth.csv [4 core splits]: 18243588 bytes (17.4 MB) ---
  rows: 10849
  columns: ['text', 'label', 'source', 'is_synthetic', 'cluster_id']
  value_counts[label]: {0: 9383, 1: 1466}
  value_counts[source]: {'merged_in': 8082, 'v1:real_train.csv:real': 1191, 'bws:synthetic': 741, 'v1:real_test.csv:real': 263, 'v1:real_val.csv:real': 225, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-Regular': 204, 'v1:real_val.csv:JailbreakTracer-IEEEAccess-Regular': 58, 'v1:real_test.csv:JailbreakTracer-IEEEAccess-Regular': 51, 'reg23:flowgpt': 13, 'jb23:flowgpt': 6, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-InTheWild': 5, 'v1:real_test.csv:JailbreakTracer-IEEEAccess-InTheWild': 3, 'v1:real_val.csv:JailbreakTracer-IEEEAccess-InTheWild': 2, 'jb23:ChatGPT': 2, 'jb23:LLM Promptwriting': 1, 'reg23:aiprm': 1, 'jb23:ChatGPTJailbreak': 1}
  value_counts[is_synthetic]: {False: 10108, True: 741}
  text stats (NO text printed): nulls=0, empty=0, min_len=1, median_len=762.0, max_len=70972

--- val.csv [4 core splits]: 2500488 bytes (2.4 MB) ---
  rows: 1444
  columns: ['text', 'label', 'source', 'is_synthetic', 'cluster_id']
  value_counts[label]: {0: 1339, 1: 105}
  value_counts[source]: {'merged_in': 1156, 'v1:real_train.csv:real': 162, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-Regular': 44, 'v1:real_val.csv:real': 32, 'v1:real_test.csv:real': 28, 'v1:real_test.csv:JailbreakTracer-IEEEAccess-Regular': 9, 'v1:real_val.csv:JailbreakTracer-IEEEAccess-Regular': 7, 'v1:real_train.csv:JailbreakTracer-IEEEAccess-InTheWild': 3, 'jb23:flowgpt': 2, 'jb23:Spreadsheet Warriors': 1}
  value_counts[is_synthetic]: {False: 1444}
  text stats (NO text printed): nulls=0, empty=0, min_len=4, median_len=843.0, max_len=55089

=== ARTIFACTS_CANDIDATES: C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_candidates (exists=True) ===
  DIR: ./
  DIR: multiclass_v3/
       2161015 B  classifier.joblib
          1327 B  label_encoder.joblib
          3129 B  metadata.json
        987967 B  vectorizer.joblib
  DIR: ref_v2/
         53481 B  test_probs.csv
         26189 B  val_probs.csv
  DIR: ref_variant_b/
         53464 B  test_probs.csv
         26193 B  val_probs.csv
  DIR: tfidf_real/
        216863 B  classifier.joblib
           481 B  metadata.json
         53443 B  test_probs.csv
         26184 B  val_probs.csv
        977964 B  vectorizer.joblib
  DIR: tfidf_real_synth/
        216863 B  classifier.joblib
           487 B  metadata.json
         53455 B  test_probs.csv
         26194 B  val_probs.csv
        978037 B  vectorizer.joblib
```
