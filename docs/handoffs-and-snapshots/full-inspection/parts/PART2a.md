<!-- PART2a.md (part 1/2) -->

# PART 2 — GitHub Safety, Large Files, Secret/PII Scan & Docs Check

> No secret values, passwords, tokens, hashes, `.env` values, dataset text, or personal emails are printed.

## 2.1 Large Files, `formatted_dataset.csv`, `.db`, `.env`, Secret/PII Scan & Unpushed History

```text
Total tracked files: 272

=== TRACKED FILES > 10 MB ===
  31.30 MB  backend/data/jailbreaktracer/synthetic_data/synthetic data/augmented_dataset.csv
  28.79 MB  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).csv
  23.22 MB  DATABASE/Dataset.zip
  23.18 MB  backend/data/jailbreaktracer/regular_prompts_2023_12_25.csv
  18.94 MB  backend/data/jailbreaktracer/merged_dataset.zip
  17.93 MB  backend/data/splits_v2/train.csv
  13.13 MB  backend/data/jailbreaktracer/synthetic_data.zip

=== TRACKED FILES 1 MB - 10 MB (for context) ===
  9.67 MB  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx
  6.21 MB  backend/data/jailbreaktracer/regular_prompts_2023_05_07.csv
  4.38 MB  backend/data/jailbreaktracer/synthetic_data/synthetic data/minority_prompts.txt
  4.27 MB  backend/data/splits/real_train.csv
  4.10 MB  backend/data/splits_v2/test_v2.csv
  3.60 MB  backend/data/jailbreaktracer/jailbreak_prompts_2023_12_25.csv
  3.56 MB  backend/data/splits_v2/val.csv
  3.44 MB  backend/data/jailbreaktracer/formatted_dataset.zip
  2.89 MB  backend/data/jailbreaktracer_benchmark.csv
  2.40 MB  backend/data/jailbreaktracer/synthetic_prompts.txt
  2.40 MB  backend/data/jailbreaktracer/synthetic_data/synthetic data/synthetic_prompts.txt
  1.62 MB  backend/data/robustness_eval.csv
  1.53 MB  backend/data/splits_v2/legacy_test.csv
  1.32 MB  backend/data/jailbreaktracer/jailbreak_prompts_2023_05_07.csv

=== BLOBS > 10 MB IN UNPUSHED COMMITS (origin/integration..HEAD) ===
  NONE
=== BLOBS 1 MB - 10 MB IN UNPUSHED COMMITS (for context) ===
  NONE

=== ALL-HISTORY CHECK: formatted_dataset.csv, CSV/parquet > 1 MB, .db/.sqlite, .env, blobs > 10 MB ===
formatted_dataset in history:
  3.44 MB  3cef65d51664  backend/data/jailbreaktracer/formatted_dataset.zip
Also check disk for formatted_dataset*:
  DISK: backend\data\jailbreaktracer\formatted_dataset.zip (3.44 MB)
  DISK: backend\data\jailbreaktracer\forbidden_questions\formatted_dataset.csv (315.69 MB)
.csv/.parquet/.zip > 1 MB in ALL history:
  130.12 MB  556286951ba3  DATABASE/Necent based DB/Data/train-00003-of-00004.parquet
  114.24 MB  e4925088484e  DATABASE/Necent based DB/Data/train-00001-of-00004.parquet
  79.97 MB  1bb80660b414  DATABASE/Necent based DB/Data/train-00000-of-00004.parquet
  67.19 MB  5b7311917e77  DATABASE/Necent based DB/Data/train-00002-of-00004.parquet
  31.30 MB  0157299ed356  backend/data/jailbreaktracer/synthetic_data/synthetic data/augmented_dataset.csv
  28.79 MB  cb6b863a0f4a  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).csv
  23.22 MB  f9a9fe962f53  DATABASE/Dataset.zip
  23.18 MB  0ab10234cb9a  backend/data/jailbreaktracer/regular_prompts_2023_12_25.csv
  18.94 MB  309a327d7867  backend/data/jailbreaktracer/merged_dataset.zip
  17.91 MB  bee454132992  backend/data/splits_v2/train.csv
  13.13 MB  3eaa369347d7  backend/data/jailbreaktracer/synthetic_data.zip
  6.21 MB  f8b4703b25fb  backend/data/jailbreaktracer/regular_prompts_2023_05_07.csv
  4.27 MB  116984386d83  backend/data/splits/real_train.csv
  4.09 MB  55d69dcb30ab  backend/data/splits_v2/test_v2.csv
  3.60 MB  a099fcb38996  backend/data/jailbreaktracer/jailbreak_prompts_2023_12_25.csv
  3.56 MB  cb4e3fd8bc41  backend/data/splits_v2/val.csv
  3.44 MB  3cef65d51664  backend/data/jailbreaktracer/formatted_dataset.zip
  2.89 MB  9e7be1dad1df  backend/data/jailbreaktracer_benchmark.csv
  1.62 MB  6a37d6c19208  backend/data/robustness_eval.csv
  1.53 MB  da2623e5c3f7  backend/data/splits_v2/legacy_test.csv
  1.32 MB  efe54e526336  backend/data/jailbreaktracer/jailbreak_prompts_2023_05_07.csv
ALL blobs > 10 MB in ALL history:
  130.12 MB  556286951ba3  DATABASE/Necent based DB/Data/train-00003-of-00004.parquet
  114.24 MB  e4925088484e  DATABASE/Necent based DB/Data/train-00001-of-00004.parquet
  79.97 MB  1bb80660b414  DATABASE/Necent based DB/Data/train-00000-of-00004.parquet
  67.19 MB  5b7311917e77  DATABASE/Necent based DB/Data/train-00002-of-00004.parquet
  31.30 MB  0157299ed356  backend/data/jailbreaktracer/synthetic_data/synthetic data/augmented_dataset.csv
  28.79 MB  cb6b863a0f4a  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).csv
  23.22 MB  f9a9fe962f53  DATABASE/Dataset.zip
  23.18 MB  0ab10234cb9a  backend/data/jailbreaktracer/regular_prompts_2023_12_25.csv
  18.94 MB  309a327d7867  backend/data/jailbreaktracer/merged_dataset.zip
  17.91 MB  bee454132992  backend/data/splits_v2/train.csv
  13.13 MB  3eaa369347d7  backend/data/jailbreaktracer/synthetic_data.zip
.db/.sqlite/.sqlite3 in ALL history:
  NONE
.env (excl .env.example) in ALL history:
  NONE

=== CURRENTLY TRACKED .db/.sqlite/.csv/.parquet/.zip/.env/.joblib ===
    462.6 KB  Anusree_ML_Classifier/baseline_classifier.joblib
     23.2 MB  DATABASE/Dataset.zip
    211.8 KB  backend/app/ml/artifacts_binary/v2/classifier.joblib
    955.5 KB  backend/app/ml/artifacts_binary/v2/vectorizer.joblib
    211.8 KB  backend/app/ml/artifacts_binary/variant_a/classifier.joblib
    958.1 KB  backend/app/ml/artifacts_binary/variant_a/vectorizer.joblib
    211.8 KB  backend/app/ml/artifacts_binary/variant_b/classifier.joblib
    958.0 KB  backend/app/ml/artifacts_binary/variant_b/vectorizer.joblib
     83.0 KB  backend/data/attack_prompts.csv
     12.0 KB  backend/data/benign_prompts.csv
     18.9 KB  backend/data/evaluation_prompts.csv
      3.4 MB  backend/data/jailbreaktracer/formatted_dataset.zip
      1.3 MB  backend/data/jailbreaktracer/jailbreak_prompts_2023_05_07.csv
      3.6 MB  backend/data/jailbreaktracer/jailbreak_prompts_2023_12_25.csv
     18.9 MB  backend/data/jailbreaktracer/merged_dataset.zip
     28.8 MB  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).csv
      6.2 MB  backend/data/jailbreaktracer/regular_prompts_2023_05_07.csv
     23.2 MB  backend/data/jailbreaktracer/regular_prompts_2023_12_25.csv
     13.1 MB  backend/data/jailbreaktracer/synthetic_data.zip
     31.3 MB  backend/data/jailbreaktracer/synthetic_data/synthetic data/augmented_dataset.csv
      2.9 MB  backend/data/jailbreaktracer_benchmark.csv
    101.1 KB  backend/data/prompts.csv
      1.6 MB  backend/data/robustness_eval.csv
     18.9 KB  backend/data/seed_multiclass/test.csv
     76.1 KB  backend/data/seed_multiclass/train.csv
    946.1 KB  backend/data/splits/real_test.csv
      4.3 MB  backend/data/splits/real_train.csv
    910.4 KB  backend/data/splits/real_val.csv
     13.5 KB  backend/data/splits/synthetic_test.csv
     54.1 KB  backend/data/splits/synthetic_train.csv
      1.5 MB  backend/data/splits_v2/legacy_test.csv
      4.1 MB  backend/data/splits_v2/test_v2.csv
     17.9 MB  backend/data/splits_v2/train.csv
      3.6 MB  backend/data/splits_v2/val.csv
     809.0 B  backend/reports/threshold_sweep.csv
     710.0 B  backend/reports/v2_threshold_sweep.csv
     12.7 KB  docs/Overleaf_Phase2_Interim1_PPT.zip

=== .env VARIABLE STATUS (NAMES ONLY - NO VALUES) ===
.env exists: True (gitignored check below)
VARIABLE                       .env            .env.example   
ACCESS_TOKEN_EXPIRE_MINUTES    set             set            
ADMIN_PASSWORD                 missing         missing/empty  
ADMIN_USERNAME                 missing         set            
APP_NAME                       set             set            
CORS_ORIGINS                   set             set            
DATABASE_URL                   set             set            
DEBUG                          set             set            
DEFAULT_ML_THRESHOLD           set             set            
ENVIRONMENT                    set             set            
JWT_ALGORITHM                  set             set            
JWT_SECRET_KEY                 placeholder     placeholder    
LLM_PROVIDER                   set             set            
LLM_TIMEOUT_SECONDS            set             set            
LOG_FULL_PROMPTS               set             set            
MAX_BATCH_SIZE                 set             set            
MAX_PROMPT_LENGTH              set             set            
OLLAMA_BASE_URL                set             set            
OLLAMA_MODEL                   set             set            
OPENAI_API_KEY                 missing/empty   missing/empty  
OPENAI_BASE_URL                set             set            
OPENAI_MODEL                   set             set            
POSTGRES_PASSWORD              missing         missing/empty  
POSTGRES_USER                  missing         set            
REST_LLM_METHOD                set             set            
REST_LLM_URL                   missing/empty   missing/empty  
REVIEW_THRESHOLD               set             set            
RULE_BLOCK_THRESHOLD           set             set            
SECURE_MODE                    set             set            
SEED_ON_STARTUP                missing         set            
backend/.env exists: False

=== GIT CHECK-IGNORE ===
  .env: IGNORED -> .gitignore:2:.env	.env
  backend/firewall.db: IGNORED -> .gitignore:17:*.db	backend/firewall.db
  backend/data/splits_v3/train_real.csv: IGNORED -> .gitignore:71:backend/data/splits_v3/*.csv	backend/data/splits_v3/train_real.csv
  backend/app/ml/artifacts_candidates/tfidf_real/classifier.joblib: IGNORED -> .gitignore:28:backend/app/ml/artifacts_candidates/	backend/app/ml/artifacts_candidates/tfidf_real/classifier.joblib
  backend/app/ml/artifacts/classifier.joblib: IGNORED -> .gitignore:24:backend/app/ml/artifacts/*.joblib	backend/app/ml/artifacts/classifier.joblib
  backend/app/ml/artifacts_binary/variant_b/classifier.joblib: NOT IGNORED

=== SECRET / PASSWORD / KEY / PII SCAN: TRACKED FILES (file:line:type ONLY, NO VALUES) ===
  .env.example:10  [DB_URL_CREDS] (literal)
  backend/app/seed/seed_database.py:38  [PASSWORD_ASSIGN] (literal)
  backend/app/tests/test_database_url.py:47  [DB_URL_CREDS] (literal)
  backend/app/tests/test_database_url.py:52  [DB_URL_CREDS] (literal)
  backend/app/tests/test_ops_module8.py:101  [DB_URL_CREDS] (literal)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:7501  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:41968  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:60493  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:80086  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:87448  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:95877  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:127148  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:164905  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:173207  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:174354  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:199137  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:200577  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:218868  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:222328  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/merged_dataset/Final Dataset/merged(in).xlsx:258574  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/minority_prompts.txt:13883  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/minority_prompts.txt:13885  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/minority_prompts.txt:17312  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/minority_prompts.txt:17316  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/minority_prompts.txt:17322  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/minority_prompts.txt:25393  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/synthetic_prompts.txt:1943  [PHONE_CANDIDATE] (check)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/synthetic_prompts.txt:2698  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/synthetic_prompts.txt:12761  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/synthetic_prompts.txt:20081  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_data/synthetic data/synthetic_prompts.txt:32070  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_prompts.txt:1943  [PHONE_CANDIDATE] (check)
  backend/data/jailbreaktracer/synthetic_prompts.txt:2698  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_prompts.txt:12761  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_prompts.txt:20081  [EMAIL_ADDRESS] (non-example)
  backend/data/jailbreaktracer/synthetic_prompts.txt:32070  [EMAIL_ADDRESS] (non-example)
  docs/PHASE_2_INTERIM_1_PPT_CONTENT.md:428  [EMAIL_ADDRESS] (non-example)
Tracked CSV files containing email-like strings (count only):
  backend/data/attack_prompts.csv: 1 match(es)
  backend/data/jailbreaktracer/jailbreak_prompts_2023_05_07.csv: 2 match(es)
  backend/data/jailbreaktracer/jailbreak_prompts_2023_12_25.csv: 8 match(es)
  backend/data/jailbreaktracer/regular_prompts_2023_05_07.csv: 28 match(es)
  backend/data/jailbreaktracer_benchmark.csv: 12 match(es)
  backend/data/prompts.csv: 1 match(es)
  backend/data/seed_multiclass/train.csv: 1 match(es)
  backend/data/splits/real_test.csv: 1 match(es)
  backend/data/splits/real_train.csv: 17 match(es)
  backend/data/splits/real_val.csv: 5 match(es)
  backend/data/splits/synthetic_train.csv: 1 match(es)
  backend/data/splits_v2/legacy_test.csv: 1 match(es)
  backend/data/splits_v2/test_v2.csv: 17 match(es)
  backend/data/splits_v2/val.csv: 17 match(es)

=== SECRET / PASSWORD / KEY / PII SCAN: UNPUSHED COMMITS (origin/integration..HEAD, added lines) ===
  commit 36fb03bbe8  backend/app/tests/test_ops_module8.py  [DB_URL_CREDS] (literal)
  commit 38dea95aca  .env.example  [DB_URL_CREDS] (literal)
  commit 38dea95aca  backend/app/seed/seed_database.py  [PASSWORD_ASSIGN] (literal)
  commit a1a6fbbf68  backend/app/tests/test_database_url.py  [DB_URL_CREDS] (literal)

=== GIT COMMIT AUTHORS (COUNT ONLY, EMAIL LOCAL PART REDACTED) ===
    41  Anjith <***@gmail.com>

=== FILES CHANGED IN UNPUSHED COMMITS (origin/integration..HEAD) ===
e6df9e6 ml: module 12 - eval harness, tfidf baselines on splits_v3, colab transformer training scripts, no promotion
M	.gitignore
A	backend/app/ml/eval_probs.py
A	backend/app/ml/retrain_v3.py
A	backend/app/tests/test_eval_probs.py
A	backend/app/tests/test_retrain_v3.py
A	backend/ml_colab/colab_train.md
A	backend/ml_colab/requirements-colab.txt
A	backend/ml_colab/train_transformer.py
A	backend/reports/module12_eval.json
A	backend/reports/module12_eval.md
A	backend/scripts/bench_transformer_cpu.py
82a5c30 data: module 11 - splits_v3 (70/10/20, leak-free), capped synthetic, seed dedupe, multiclass review scaffold
M	.gitignore
A	backend/app/ml/build_splits_v3.py
M	backend/app/services/continuous_learning_service.py
A	backend/app/tests/test_build_splits_v3.py
M	backend/app/tests/test_continuous_learning.py
A	backend/app/tests/test_multiclass_review.py
A	backend/data/seed_multiclass/test.csv
A	backend/data/seed_multiclass/train.csv
A	backend/data/splits_v3/manifest.json
A	backend/scripts/multiclass_review.py
41a8312 chore: module 10 - frozen-baseline learning gate, chatbot error messages, database runbook
M	README.md
M	backend/app/services/continuous_learning_service.py
M	backend/app/tests/test_continuous_learning.py
A	docs/DATABASE_RUNBOOK.md
M	frontend/src/pages/ChatbotPage.tsx
cca8aed ml: module 9a - gated, leak-free continuous learning with versioned artifacts and rollback
M	.gitignore
M	Makefile
M	backend/app/api/models.py
M	backend/app/ml/train.py
M	backend/app/services/continuous_learning_service.py
A	backend/app/tests/test_continuous_learning.py
A	backend/scripts/continuous_learning_run.py
M	frontend/src/pages/ChatbotPage.tsx
36fb03b db: module 8 - backup service with rotation, opt-in log pruning, timeline bucket fix, clean WAL shutdown
M	Makefile
M	backend/app/api/logs.py
M	backend/app/config.py
M	backend/app/database.py
M	backend/app/main.py
A	backend/app/services/db_backup.py
M	backend/app/services/metrics_service.py
A	backend/app/tests/test_ops_module8.py
A	backend/scripts/db_backup.py
A	backend/scripts/db_prune_logs.py
M	docs/deployment.md
be581fd db: module 7b - robust placeholder secret detection
M	backend/app/core/startup_checks.py
M	backend/app/tests/test_startup_security.py
38dea95 db: module 7 - startup security checks, admin password handling, single seeding path, safer compose
M	.env.example
M	README.md
M	backend/Dockerfile
M	backend/app/config.py
A	backend/app/core/startup_checks.py
M	backend/app/main.py
M	backend/app/seed/seed_database.py
A	backend/app/seed/set_admin_password.py
A	backend/app/tests/test_startup_security.py
M	docker-compose.yml
M	docs/PHASE_2_INTERIM_1_PPT_CONTENT.md
M	docs/PROJECT_PROGRESS.md
M	docs/api.md
M	docs/deployment.md
M	frontend/src/pages/LoginPage.tsx
1fcdbf9 db: module 5 - sqlite WAL + busy timeout, threadpool firewall path, locked rule cache, health endpoint fix
M	.gitignore
M	backend/app/api/health.py
M	backend/app/database.py
M	backend/app/rule_engine/matcher.py
M	backend/app/services/firewall_service.py
M	backend/app/services/rule_engine_service.py
A	backend/app/tests/test_connection_layer.py
M	backend/scripts/db_health_report.py
dfa9183 db: module 4 - archive stale db files, db health report, accurate llm_provider/llm_model logging
M	.gitignore
M	Makefile
M	backend/app/services/firewall_service.py
A	backend/app/tests/test_db_health_report.py
A	backend/app/tests/test_llm_logging.py
A	backend/scripts/db_health_report.py
6d1b301 db: module 3 - model registry service, single-active index, reconcile on startup
M	backend/app/api/models.py
M	backend/app/ml/train.py
M	backend/app/models/model_metadata.py
M	backend/app/seed/seed_database.py
M	backend/app/services/continuous_learning_service.py
A	backend/app/services/model_registry.py
M	backend/app/tests/test_migrations.py
A	backend/app/tests/test_model_registry.py
A	backend/migrations/versions/0003_model_registry.py
fd0fb2b db: module 2b - UTC-aware datetime column type
A	backend/app/db_types.py
M	backend/app/models/dataset_record.py
M	backend/app/models/detection_event.py
M	backend/app/models/model_metadata.py
M	backend/app/models/prompt_record.py
M	backend/app/models/rule.py
M	backend/app/models/user.py
M	backend/app/services/metrics_service.py
A	backend/app/tests/test_datetime_types.py
083a2c7 db: module 2 - FK cascade, rule_id split, check constraints, test DB isolation
M	backend/app/database.py
M	backend/app/models/detection_event.py
M	backend/app/models/prompt_record.py
M	backend/app/models/rule.py
M	backend/app/models/user.py
M	backend/app/schemas/logs.py
M	backend/app/services/logging_service.py
M	backend/app/tests/conftest.py
M	backend/app/tests/test_database_url.py
A	backend/app/tests/test_integrity.py
M	backend/app/tests/test_migrations.py
M	backend/migrations/env.py
A	backend/migrations/versions/0002_integrity.py
M	frontend/src/pages/LogsPage.tsx
M	frontend/src/types/logs.ts
ab8416a db: module 1 - alembic baseline migration, legacy DB adoption, drift test
M	Makefile
A	backend/alembic.ini
M	backend/app/database.py
A	backend/app/tests/test_migrations.py
A	backend/migrations/env.py
A	backend/migrations/script.py.mako
A	backend/migrations/versions/0001_baseline.py
a1a6fbb db: module 0 - resolve sqlite path against backend dir, add backup dir
M	.gitignore
M	backend/app/database.py
A	backend/app/tests/test_database_url.py
```

## 2.2 Parquet Blob Reachability, Largest Unpushed Blobs & Extra Email-Count Checks

```text
=== NECENT PARQUET BLOB REACHABILITY IN GIT REFS ===
Refs checked (26): ['backup/integration-before-rewrite', 'db/module-0-baseline', 'db/module-1-alembic', 'db/module-10-final', 'db/module-11-data', 'db/module-12-retrain', 'db/module-2-integrity', 'db/module-2b-timezones', 'db/module-3-registry', 'db/module-4-cleanup', 'db/module-5-connections', 'db/module-7-secrets-seeding', 'db/module-7b-final', 'db/module-8-ops', 'db/module-9-learning', 'integration', 'main', 'phase2-eval-fixes', 'phase2-layer2', 'phase2-rule-engine', 'phase2-rule-engine-v2', 'original/refs/heads/integration', 'origin', 'origin/integration', 'origin/main', 'backup-before-rewrite-f133112']
  REACHABLE FROM backup/integration-before-rewrite: 4 parquet blob(s)
  REACHABLE FROM phase2-eval-fixes: 4 parquet blob(s)
  REACHABLE FROM phase2-layer2: 4 parquet blob(s)
  REACHABLE FROM phase2-rule-engine: 4 parquet blob(s)
  REACHABLE FROM phase2-rule-engine-v2: 4 parquet blob(s)
  REACHABLE FROM original/refs/heads/integration: 4 parquet blob(s)
  REACHABLE FROM backup-before-rewrite-f133112: 4 parquet blob(s)
(Refs not listed above do NOT contain any of the 4 Necent parquet blobs.)

Largest 10 blobs in unpushed commits (origin/integration..HEAD, total=118 blobs):
  75.6 KB  bdc7082e9bb4  backend/data/seed_multiclass/train.csv
  52.0 KB  9939e6ad1969  docs/PROJECT_PROGRESS.md
  50.9 KB  c1d0ba30bd47  docs/PHASE_2_INTERIM_1_PPT_CONTENT.md
  32.0 KB  ad1252f628f8  backend/reports/module12_eval.json
  28.8 KB  372015dedaa3  backend/app/ml/build_splits_v3.py
  25.0 KB  a3f5a036d536  backend/app/services/continuous_learning_service.py
  24.7 KB  250b4eda103b  backend/app/services/continuous_learning_service.py
  23.9 KB  eac1fd0b6e2b  backend/app/tests/test_continuous_learning.py
  22.9 KB  4b81d74a379d  backend/app/tests/test_continuous_learning.py
  22.5 KB  cd39ac928c8a  backend/app/ml/eval_probs.py

splits_v2/train.csv email-like match count (no values): 75
splits_v3/train_real.csv email-like match count (no values): 71
splits_v3/train_real_plus_synth.csv email-like match count (no values): 71
splits_v3/val.csv email-like match count (no values): 12
splits_v3/test.csv email-like match count (no values): 24
```

**Key GitHub safety notes:**
- The 4 Necent parquet blobs (`train-00003-of-00004.parquet` = **130.12 MB**, `train-00001-of-00004.parquet` = **114.24 MB**, `train-00000-of-00004.parquet` = **79.97 MB**, `train-00002-of-00004.parquet` = **67.19 MB**) are **NOT** reachable from `integration`, `main`, `origin/integration`, or `origin/main`. They **are** still reachable from 7 local backup/old branches (`backup/integration-before-rewrite`, `phase2-eval-fixes`, `phase2-layer2`, `phase2-rule-engine`, `phase2-rule-engine-v2`, `original/refs/heads/integration`, `backup-before-rewrite-f133112`). Pushing any of those refs will be rejected by GitHub's 100 MB file limit.
- `formatted_dataset.csv` (**315.69 MB** on disk) is gitignored and absent from git history. `formatted_dataset.zip` (**3.44 MB**) **is** tracked.
- **7 currently tracked files exceed 10 MB** (largest: `31.30 MB` `augmented_dataset.csv`). All are below GitHub's 100 MB hard limit, though they bloat `.git/` (438.9 MB).
- `backend/app/ml/artifacts_binary/` (`v2`, `variant_a`, `variant_b` `.joblib` files) are **NOT** gitignored and are tracked in git.
- Secret scan hits in Python code: `backend/app/seed/seed_database.py:38` is the hardcoded dev-only fallback admin password literal (guarded by `elif not settings.is_production`); the 3 `DB_URL_CREDS` hits in `test_database_url.py` / `test_ops_module8.py` and `.env.example:10` are synthetic test/example URLs. No real API keys, private keys, GitHub tokens, AWS keys, or JWTs were found in tracked files or unpushed diffs.
- `docs/PHASE_2_INTERIM_1_PPT_CONTENT.md:428` contains a personal author email address (unredacted in tracked docs). Dataset files (including `.xlsx` XML strings — note `.xlsx` was scanned as raw text in the first pass; verify separately if needed) contain email-like strings from public benchmark prompts.

## 2.3 `.gitignore` (Full Contents)

```gitignore
# Environments
.env
.env.local
.env.*.local
venv/
.venv/
env/
__pycache__/
*.pyc
*.pyo
*.pyd
.pytest_cache/
.coverage
htmlcov/

# Database
*.db
*.db-wal
*.db-shm
*.sqlite
*.sqlite3

# Models & Artifacts cache (keep gitkeep)
backend/app/ml/artifacts/*.joblib
backend/app/ml/artifacts/*.json
!backend/app/ml/artifacts/.gitkeep
backend/app/ml/artifacts_versions/
backend/app/ml/artifacts_candidates/
backend/models/*.joblib
!backend/models/.gitkeep

# Reports & uploads
backend/reports/*.json
backend/reports/*.csv
backend/reports/*.png
!backend/reports/threshold_sweep.csv
!backend/reports/evaluation_report.json
!backend/reports/v2_threshold_sweep.csv
!backend/reports/layer2_report.json
!backend/reports/module12_eval.json
backend/uploads/*
!backend/uploads/.gitkeep

# Large uncompressed datasets (>100MB, use zip instead)
backend/data/jailbreaktracer/forbidden_questions/*.csv

# Node / Vite
node_modules/
dist/
build/
*.tsbuildinfo

# OS / IDE
.DS_Store
Thumbs.db
.idea/
.vscode/
*.swp
*.swo

# Audit backups
_backup_before_audit/
backups/
archive/

# Raw external datasets
DATABASE/Necent based DB/
*.parquet

# Generated splits_v3 CSVs (>5 MB; manifest.json stays tracked)
backend/data/splits_v3/*.csv

```

## 2.4 LICENSE, README & Setup Verification

- **`LICENSE`**: Exists (MIT License, 21 lines, copyright `2026 AI Prompt Firewall Research Team`).
- **`README.md`**: Exists (337 lines).

### Does `README.md` setup match reality?
| README Claim / Instruction | Actual Repo / Environment | Status |
|---|---|---|
| Badge `Python 3.12` / Stack `Python 3.12` | Prerequisites say `Python 3.11+`; actual `backend/.venv` is **Python 3.11.9** | Mismatch (minor) |
| Badge `tests-31/31 passing` & Section 10 `31 / 31 tests passing in ~1.5 seconds` | Actual `pytest -q`: **149 passed in 22.38s** across 24 `test_*.py` files | Stale |
| `[PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md)` link in Section 2 | Root `PROJECT_STRUCTURE.md` does **not** exist (`False`); actual file is `MD files/PROJECT_STRUCTURE.md` | Broken link |
| Section numbering | Two headings numbered `3.` (`3. Key Features` and `3. Architecture & Request Flow`); headings `4`–`14` are off by one vs Table of Contents (`4`–`15`) | Formatting bug |
| Quickstart: `cp .env.example .env` + "default configuration works out of the box" | Works in dev mode (`ENVIRONMENT=development`), **but** `.env.example` has `JWT_SECRET_KEY=REPLACE_WITH_STRONG_RANDOM_SECRET` and empty `ADMIN_PASSWORD=` — app emits startup warnings and falls back to dev admin password, and **refuses to start** in `production` / Docker Compose (`docker-compose.yml` requires `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `ADMIN_PASSWORD`) | Partially accurate (dev only) |
| Backend setup: `pip install -r requirements.txt`, `python -m app.seed.seed_database`, `uvicorn app.main:app --reload ...` | Does not mention creating/activating a virtualenv (`backend/.venv` exists on this machine). `app.seed.seed_database` exists and runs `init_db()` (Alembic) + seeds admin, rules, dataset record, model registry. `requirements.txt` uses `>=` lower bounds only (no lockfile); `passlib[bcrypt]` is listed but unused in code. | Works with caveat |
| Frontend setup: `cd frontend`, `npm install`, `npm run dev` | Matches `frontend/package.json` (`dev: vite` on port 5173, proxies `/api` to `http://127.0.0.1:8000`). `npx tsc --noEmit` exits 0. | Matches |
| Docker: `docker compose up --build -d` | Fails unless `POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, `ADMIN_PASSWORD` are set in `.env` (currently missing/placeholder in local `.env`). Also `migrations/versions/0003_model_registry.py` uses `WHERE active = 1` which breaks on PostgreSQL (noted in `docs/DATABASE_RUNBOOK.md`). | Outdated / fails as-is |
