# PART 1 — Repository State, Structure, Checks & Versions

> Read-only inspection performed on `2026-12-21` (local/free only). Note: `backend/.venv/Scripts/python.exe` wraps the WindowsApps Python 3.11.9 store shim, so Python/pytest/alembic/uvicorn commands ran against that venv. All DB commands ran against a SQLite backup API copy (`mode=ro` source) at `C:\Users\Anjith S\.gemini\antigravity\brain\14a1bacf-75db-4ce9-866a-3d1f1e44f19e\scratch\firewall_copy.db`.

## 1.0 Initial SHA-256 Snapshot (FIRST — Before Any DB Copy or Command)

Note: At repo root, `artifacts_binary/` and `splits_v3/` do not exist; their actual paths are `backend/app/ml/artifacts_binary/` and `backend/data/splits_v3/`. Final SHA-256 snapshot and comparison appear in `PART7.md`.

```text
DIR EXISTS: backend/app/ml/artifacts
DIR MISSING: artifacts_binary
DIR EXISTS: backend/app/ml/artifacts_binary
SPLITS DIR EXISTS: backend/data/splits_v3
B9B446194A74642F98E2B1E5A74D7C3BEC0291034AA4F738FA9234539952BE35  1732  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\classification_report.json
4E8081616C0013AC441E2AC98960C2ED0B1ADC94962895DEDE060D7B8FEF46F8  1098695  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\classifier.joblib
FC971C41C92AB4598B0B3F670D5BEB61A04F6708DED9F804AD58144A4A7E6542  1450  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\confusion_matrix.json
21B786E9CF50722319309B4F0EA775F4C0DF9D6F99A846BAE7F7EE4C06D6F515  11169  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\feature_importance.json
FCAC2B388A61EFC95C19B3BC49995340AAB39AE1B230BF3EB09A7062F3493D01  1327  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\label_encoder.joblib
6EF7747376C7FCB1D66139B82F4CD6A56F59918878B5C42DAAE54F0C51A4F778  640  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\model_metadata.json
7089DD405BEB731FD521714BE857216E1807B098689B8DB445C51C798153F7A6  508315  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts\vectorizer.joblib
03472B885409010B75F506CE6D0F7CEF9D535D12E88FAD12A07E2F54B3AAE90C  216863  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\v2\classifier.joblib
AF2698BCB6E5DB036F8CA8C96D0C1C7946C013C3FBE4FC479AC2FF0F62EDE4C3  1418  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\v2\metadata.json
C75D9E37CC70F1966B8226E082B205BACDD44C4B2F5890FA421EABBB88FFF828  978428  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\v2\vectorizer.joblib
349CD518D8A4384B1DA14BC0C3C2F04D0E3A5D8A7AA178F8A7BF2E376BC18DFD  216863  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_a\classifier.joblib
E112CF15F1F73C3C0362CE83D7241F06FF7828E226D29EDE2B5009E46F5794EA  1134  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_a\metadata.json
D3A303BB6ED340F06569E600D1E06BDD7750130947359D569D20D02293A99067  981048  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_a\vectorizer.joblib
AA444302B0C4B843A7F17B8634840DDF7AEACCD11C96E8598DB6C57023E1EC78  216863  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_b\classifier.joblib
E713F781B6EAA9268D2CDC7475F35B757835A7EFA5CBC9A49140F321DFF8462C  1158  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_b\metadata.json
D2CBE13B129BEC62F22AEF72CC2EB4538D7399DF06E60431F135D22B9E9E6720  980947  C:\Users\Anjith S\Desktop\PI_fireWall\backend\app\ml\artifacts_binary\variant_b\vectorizer.joblib
49B3F9782D3D643EB30EF67EECA07A69FE046C56DE34815899F6D00DE212D9A3  682182  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\multiclass_reserved_full.csv
ACDEC910E8720E55717BFAC6F7D05E189EEC7FBF4E3C8E0590B8D935D551B511  163695  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\multiclass_review_sheet.csv
8F674BA0101909B66C50393F7013640DBE3A56DEA2AADC82F095E27C11E8C68D  5213719  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\test.csv
8E46AB0B0C8727565D40A40DA05E8B643C7B352C172FEB9985C3B8F0254034E8  18123008  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\train_real.csv
5C6F47E24B1F1106D0812D459FD0554F0D92CEF45C439BC5064D5D03C383AC3C  18243588  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\train_real_plus_synth.csv
DDDAAEB0E4E8B7BE27268B2DF5AAFB5AF3C389EF05018861218A7B3CCCFCA67B  2500488  C:\Users\Anjith S\Desktop\PI_fireWall\backend\data\splits_v3\val.csv
459064BD83FBD9FAD6324AEE8174F5F4F8C860E75BE94462E87F45A5FE77B4EA  184320  C:\Users\Anjith S\Desktop\PI_fireWall\backend\firewall.db
```

## 1.1 Git State, Alembic, Health Report & Pytest (Real Command Output)

```text
=== git status (rc=0) ===
On branch integration
Your branch is ahead of 'origin/integration' by 14 commits.
  (use "git push" to publish your local commits)

Untracked files:
  (use "git add <file>..." to include in what will be committed)
	docs/CODE_HANDOFF_PARTS_1_TO_10.md

nothing added to commit but untracked files present (use "git add" to track)
=== git rev-list ahead/behind (integration) (rc=0) ===
14	0
=== git rev-list ahead/behind (main) (rc=0) ===
0	0
=== git branch -a -vv (rc=0) ===
backup/integration-before-rewrite f133112 docs: add Phase II Interim 1 presentation content and Overleaf Beamer LaTeX deck
  db/module-0-baseline              a1a6fbb db: module 0 - resolve sqlite path against backend dir, add backup dir
  db/module-1-alembic               ab8416a db: module 1 - alembic baseline migration, legacy DB adoption, drift test
  db/module-10-final                41a8312 chore: module 10 - frozen-baseline learning gate, chatbot error messages, database runbook
  db/module-11-data                 82a5c30 data: module 11 - splits_v3 (70/10/20, leak-free), capped synthetic, seed dedupe, multiclass review scaffold
  db/module-12-retrain              e6df9e6 ml: module 12 - eval harness, tfidf baselines on splits_v3, colab transformer training scripts, no promotion
  db/module-2-integrity             083a2c7 db: module 2 - FK cascade, rule_id split, check constraints, test DB isolation
  db/module-2b-timezones            fd0fb2b db: module 2b - UTC-aware datetime column type
  db/module-3-registry              6d1b301 db: module 3 - model registry service, single-active index, reconcile on startup
  db/module-4-cleanup               dfa9183 db: module 4 - archive stale db files, db health report, accurate llm_provider/llm_model logging
  db/module-5-connections           1fcdbf9 db: module 5 - sqlite WAL + busy timeout, threadpool firewall path, locked rule cache, health endpoint fix
  db/module-7-secrets-seeding       38dea95 db: module 7 - startup security checks, admin password handling, single seeding path, safer compose
  db/module-7b-final                be581fd db: module 7b - robust placeholder secret detection
  db/module-8-ops                   36fb03b db: module 8 - backup service with rotation, opt-in log pruning, timeline bucket fix, clean WAL shutdown
  db/module-9-learning              cca8aed ml: module 9a - gated, leak-free continuous learning with versioned artifacts and rollback
* integration                       e6df9e6 [origin/integration: ahead 14] ml: module 12 - eval harness, tfidf baselines on splits_v3, colab transformer training scripts, no promotion
  main                              8a7acb8 [origin/main] docs: add comprehensive project progress report, phase 1 design docs, and reorganize MD files
  phase2-eval-fixes                 2b65381 step 8: remove stale benchmark claims and fix L1/L2 pipeline docs
  phase2-layer2                     6e594dd step 9: integrate v2 artifacts as selectable variant and keep variant_b default
  phase2-rule-engine                dfa1286 WIP draft (old spec)
  phase2-rule-engine-v2             6e594dd step 9: integrate v2 artifacts as selectable variant and keep variant_b default
  remotes/origin/HEAD               -> origin/main
  remotes/origin/integration        9d7259f feat: session-level multi-turn risk memory (decayed noisy-OR over conversation history, conservative 0.50 floor), stateful /api/llm/chat, chatbot uses conversation_id
  remotes/origin/main               8a7acb8 docs: add comprehensive project progress report, phase 1 design docs, and reorganize MD files
=== git remote -v (redacted) (rc=0) ===
origin	https://github.com/anjithscse-arch/Jailbreak-firewall.git (fetch)
origin	https://github.com/anjithscse-arch/Jailbreak-firewall.git (push)
=== git log -n 25 (rc=0) ===
e6df9e6 2026-12-21 16:16:16 +0530 Anjith | ml: module 12 - eval harness, tfidf baselines on splits_v3, colab transformer training scripts, no promotion
82a5c30 2026-12-20 16:41:15 +0530 Anjith | data: module 11 - splits_v3 (70/10/20, leak-free), capped synthetic, seed dedupe, multiclass review scaffold
41a8312 2026-12-20 16:23:20 +0530 Anjith | chore: module 10 - frozen-baseline learning gate, chatbot error messages, database runbook
cca8aed 2026-12-20 16:15:57 +0530 Anjith | ml: module 9a - gated, leak-free continuous learning with versioned artifacts and rollback
36fb03b 2026-12-20 16:06:53 +0530 Anjith | db: module 8 - backup service with rotation, opt-in log pruning, timeline bucket fix, clean WAL shutdown
be581fd 2026-12-20 15:58:55 +0530 Anjith | db: module 7b - robust placeholder secret detection
38dea95 2026-12-19 11:30:34 +0530 Anjith | db: module 7 - startup security checks, admin password handling, single seeding path, safer compose
1fcdbf9 2026-12-19 11:22:43 +0530 Anjith | db: module 5 - sqlite WAL + busy timeout, threadpool firewall path, locked rule cache, health endpoint fix
dfa9183 2026-12-19 11:18:14 +0530 Anjith | db: module 4 - archive stale db files, db health report, accurate llm_provider/llm_model logging
6d1b301 2026-12-19 11:10:59 +0530 Anjith | db: module 3 - model registry service, single-active index, reconcile on startup
fd0fb2b 2026-12-19 11:03:53 +0530 Anjith | db: module 2b - UTC-aware datetime column type
083a2c7 2026-12-19 10:57:23 +0530 Anjith | db: module 2 - FK cascade, rule_id split, check constraints, test DB isolation
ab8416a 2026-12-19 10:27:22 +0530 Anjith | db: module 1 - alembic baseline migration, legacy DB adoption, drift test
a1a6fbb 2026-12-19 10:16:56 +0530 Anjith | db: module 0 - resolve sqlite path against backend dir, add backup dir
9d7259f 2026-12-19 09:48:53 +0530 Anjith | feat: session-level multi-turn risk memory (decayed noisy-OR over conversation history, conservative 0.50 floor), stateful /api/llm/chat, chatbot uses conversation_id
ed97d45 2026-12-17 15:30:57 +0530 Anjith | chore: ignore raw Necent parquet dataset
57ef8d6 2026-12-17 15:12:15 +0530 Anjith | docs: add Phase II Interim 1 presentation content and Overleaf Beamer LaTeX deck
5b464b4 2026-12-15 15:12:44 +0530 Anjith | fix: auth on read routes, multi-turn chat inspection, fail-closed ML fallback
8347406 2026-12-15 15:04:26 +0530 Anjith | fix: 3 HTTP 500 routes (numpy bool, ORM serialization) with tests
017b156 2026-12-11 10:48:41 +0530 Anjith | step 2: precision gating, RULE-DIR-001 split, OBF-003 tightening, and calibration metadata
3c95f44 2026-12-11 10:23:06 +0530 Anjith | step 1: baseline evaluation and label-noise audit on splits_v2
3f1371d 2026-12-11 09:56:22 +0530 Anjith | step 9: integrate v2 artifacts as selectable variant and keep variant_b default
97ab9d4 2026-12-11 09:45:38 +0530 Anjith | step 8: run one-time frozen Step 8 evaluation on test_v2 and legacy_test
b9a666e 2026-12-11 09:41:16 +0530 Anjith | step 7: generate val robustness set and evaluate frozen v2 preprocessing
4fbe8ca 2026-12-11 09:39:01 +0530 Anjith | step 6: add validation error analysis script and audit top FPs/FNs
=== git rev-parse HEAD (rc=0) ===
e6df9e6f2bc827381af9d1ddbedc7a0b1c0b65f7
=== git branch --show-current (rc=0) ===
integration

=== alembic current (on DB copy) (rc=0) ===
0003_model_registry (head)
STDERR: INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Will assume non-transactional DDL.

=== alembic check (on DB copy) (rc=0) ===
No new upgrade operations detected.
STDERR: INFO  [alembic.runtime.migration] Context impl SQLiteImpl.
INFO  [alembic.runtime.migration] Will assume non-transactional DDL.
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.schemas
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.tables
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.types
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.constraints
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.defaults
INFO  [alembic.runtime.plugins] setting up autogenerate plugin alembic.autogenerate.comments

=== db_health_report.py (on DB copy) (rc=0) ===
[INFO] target: C:\Users\Anjith S\.gemini\antigravity\brain\14a1bacf-75db-4ce9-866a-3d1f1e44f19e\scratch\firewall_copy.db
[PASS] alembic_version: at head 0003_model_registry
[PASS] integrity_check: ok
[PASS] foreign_key_check: 0 issues
[INFO] row_counts: alembic_version=1, dataset_records=2, detection_events=21, detection_rules=27, model_metadata=4, prompt_records=23, users=1
[PASS] orphan_detection_events: count=0
[PASS] active_model_metadata: active_count=1
[PASS] check_values: all 5 CHECK columns valid
[PASS] legacy_rule_id_sentinel: count=0
[WARN] llm_called_null_model: count=7
[INFO] llm_provider_set_when_not_called: count=16 (legacy rows from pre-Module 4 logging bug)
[INFO] duplicate_prompt_hashes: duplicate_groups=7, extra_rows=7
[INFO] prompt_records_timestamps: min=2026-09-09 14:02:49.681425, max=2026-12-19 04:15:33.666324
[INFO] rules_null_calibrated_precision: count=18

Summary: 14 checks, 0 FAIL, 1 WARN

=== pytest -q (rc=0) ===
........................................................................ [ 48%]
........................................................................ [ 96%]
.....                                                                    [100%]
149 passed in 22.38s
```

## 1.2 Node / npm / npx & Frontend Typecheck (`npx tsc --noEmit`)

```text
=== NODE / NPM / NPX VERSIONS ===
node: v24.13.1
npm:  11.13.0
npx:  11.13.0

=== FRONTEND: npx tsc --noEmit (cwd=frontend) ===
(no stdout/stderr errors)
TSC_EXIT_CODE=0

=== NOTE ON backend/firewall.db-wal / -shm ===
Directory listing shows backend/firewall.db-wal and backend/firewall.db-shm exist next to backend/firewall.db (read-only sqlite3 backup API copy was taken from backend/firewall.db opened with ?mode=ro).
```

## 1.3 Python Version, `pip list`, Folder Sizes & Depth-3 Tree

```text
=== PYTHON VERSION ===
3.11.9 (tags/v3.11.9:de54cf5, Apr  2 2024, 10:12:12) [MSC v.1938 64 bit (AMD64)]
=== PIP LIST (backend/.venv) ===
Package           Version
----------------- ----------
aiofiles          25.1.0
alembic           1.20.1
annotated-doc     0.0.7
annotated-types   0.8.0
anyio             4.16.0
bcrypt            5.1.0
certifi           2026.11.20
cffi              2.1.1
click             8.5.1
cloudpickle       3.1.3
colorama          0.4.6
contourpy         1.3.3
cryptography      51.0.1
cycler            0.12.1
ecdsa             0.19.2
fastapi           0.166.0
fonttools         4.69.1
h11               0.16.0
httpcore          1.0.9
httptools         0.9.0
httpx             0.29.0
idna              3.21
ImageIO           2.38.2
iniconfig         2.3.1
joblib            1.6.0
kiwisolver        1.5.1
lazy-loader       0.6
lime              0.2.0.1
Mako              1.4.3
MarkupSafe        3.0.4
matplotlib        3.11.2
narwhals          2.31.0
networkx          3.6.1
numpy             2.4.6
opentelemetry-api 1.46.1
packaging         26.4
pandas            3.1.2
passlib           1.9.6
pillow            13.0.0
pip               26.3.1
pluggy            1.7.0
pyasn1            0.6.5
pycparser         3.12
pydantic          2.14.4
pydantic_core     2.50.5
pydantic-settings 2.16.4
Pygments          2.21.0
pyparsing         3.3.3
pytest            9.2.0
pytest-asyncio    1.5.0
python-dateutil   4.0.0
python-dotenv     1.2.4
python-jose       3.5.0
python-multipart  0.0.34
PyYAML            6.0.4
rsa               4.9.1
scikit-image      0.26.0
scikit-learn      1.9.1
scipy             1.17.1
setuptools        65.5.0
six               1.17.0
SQLAlchemy        2.1.10
starlette         1.10.0
threadpoolctl     3.8.0
tifffile          2026.3.3
tqdm              4.70.1
typing_extensions 4.16.0
typing-inspection 0.4.5
tzdata            2026.6
uvicorn           0.56.0
watchfiles        1.3.0
websockets        17.4

=== TOP-LEVEL FOLDER SIZES (excl .git/node_modules/.venv/__pycache__) ===
    3.8 MB  _backup_before_audit/
   29.3 KB  Anjith_Rule_Engine/
  478.1 KB  Anusree_ML_Classifier/
  265.0 KB  archive/
   28.1 KB  Asna_Backend/
   51.6 KB  Aswathy_Frontend/
  557.0 MB  backend/
  876.0 KB  backups/
  414.7 MB  DATABASE/
  983.2 KB  docs/
 1016.8 KB  frontend/
  101.1 KB  MD files/

=== LARGE SUBFOLDER SIZES (backend/, frontend/, DATABASE/, backups/, archive/, _backup_before_audit/) ===
  545.4 MB  backend/data/
   11.1 MB  backend/app/ml/
    1.5 MB  backend/app/ml/artifacts/
    3.4 MB  backend/app/ml/artifacts_binary/
    5.6 MB  backend/app/ml/artifacts_candidates/
   88.1 KB  backend/reports/
  414.7 MB  DATABASE/
  876.0 KB  backups/
  265.0 KB  archive/
    3.8 MB  _backup_before_audit/
  151.3 KB  frontend/src/
  743.1 KB  frontend/dist/
  438.9 MB  .git/
  521.8 MB  backend/.venv/
  134.3 MB  frontend/node_modules/

=== FOLDER TREE (DEPTH 3; skip .git, node_modules, .venv, caches) ===
.git/ [skipped]
.pytest_cache/ [skipped]
_backup_before_audit/
  Anjith_Rule_Engine/
    __pycache__/ [skipped]
    normalizer.py
    pseudocode_presentation.md
    results_log.md
    rules.py
    test_rules.py
  Anusree_ML_Classifier/
    baseline_classifier.joblib
  backend/
    app/
    reports/
    firewall.db
Anjith_Rule_Engine/
  __pycache__/ [skipped]
  normalizer.py
  pseudocode_presentation.md
  results_log.md
  rules.py
  test_rules.py
Anusree_ML_Classifier/
  baseline_classifier.joblib
  classifier_report.md
  pseudocode_presentation.md
  train_baseline.py
archive/
  legacy_db/
    MANIFEST.txt
    md_files_firewall_2026-10-03.db
    root_firewall_2026-10-23.db
Asna_Backend/
  __pycache__/ [skipped]
  api_spec.md
  database.py
  firewall_logs.db
  main.py
  pseudocode_presentation.md
  requirements.txt
Aswathy_Frontend/
  demo_slides/
    slides.html
  app.js
  evaluation_concept.md
  index.html
  pseudocode_presentation.md
  style.css
backend/
  .pytest_cache/ [skipped]
  .venv/ [skipped]
  app/
    __pycache__/ [skipped]
    api/
    core/
    llm/
    ml/
    models/
    rule_engine/
    schemas/
    seed/
    services/
    tests/
    __init__.py
    config.py
    database.py
    db_types.py
    dependencies.py
    main.py
  data/
    jailbreaktracer/
    seed_multiclass/
    splits/
    splits_v2/
    splits_v3/
    attack_prompts.csv
    benign_prompts.csv
    evaluation_prompts.csv
    jailbreaktracer_benchmark.csv (2.9 MB)
    prompts.csv
    robustness_eval.csv (1.6 MB)
  migrations/
    __pycache__/ [skipped]
    versions/
    env.py
    script.py.mako
  ml_colab/
    __pycache__/ [skipped]
    colab_train.md
    requirements-colab.txt
    train_transformer.py
  reports/
    evaluation_report.json
    layer2_report.json
    module12_eval.json
    module12_eval.md
    multiturn_eval.json
    threshold_sweep.csv
    v2_threshold_sweep.csv
  scripts/
    __pycache__/ [skipped]
    bench_transformer_cpu.py
    continuous_learning_run.py
    db_backup.py
    db_health_report.py
    db_prune_logs.py
    eval_multiturn.py
    multiclass_review.py
    step1_baseline.py
    step1_label_noise_audit.py
    step2_precision.py
  alembic.ini
  Dockerfile
  firewall.db
  firewall.db-shm
  firewall.db-wal
  pyproject.toml
  requirements.txt
backups/
  .firewall_20261220_160436_manual.db.tmp-shm
  .firewall_20261220_160436_manual.db.tmp-wal
  firewall_20261219_101443_pre_module0.db
  firewall_20261219_104137_pre_module2.db
  firewall_20261219_110828_pre_module3.db
  firewall_20261220_155950_pre_live_migration.db
  firewall_20261220_160436_manual.db
  firewall_20261220_160436_manual.db-shm
  firewall_20261220_160436_manual.db-wal
DATABASE/
  Necent based DB/
    Data/
    gitattributes
    README.md
  Dataset.zip (23.2 MB)
docs/
  latex_ppt/
    main.tex
    README.md
    references.bib
  api.md
  architecture.md
  base_paper_data.md
  CODE_HANDOFF_PARTS_1_TO_10.md
  database.md
  DATABASE_RUNBOOK.md
  deployment.md
  ml-pipeline.md
  Overleaf_Phase2_Interim1_PPT.zip
  PHASE_1_DESIGN_DOCUMENTATION.md
  PHASE_2_INTERIM_1_PPT_CONTENT.md
  presentation_slides.md
  presentation_slides.pptx
  project-report.md
  PROJECT_PROGRESS.md
  testing.md
  use_case_diagram.md
frontend/
  dist/ [skipped]
  node_modules/ [skipped]
  src/
    api/
    components/
    pages/
    styles/
    types/
    App.tsx
    main.tsx
  Dockerfile
  index.html
  nginx.conf
  package-lock.json
  package.json
  postcss.config.js
  tailwind.config.js
  tsconfig.json
  tsconfig.node.json
  vite.config.ts
MD files/
  LAYER_1_DESIGN_AND_PREPROCESSING.md
  PHASE_1_DESIGN_DOCUMENTATION.md
  PROJECT_STRUCTURE.md
  second_interim.md
.env
.env.example
.gitignore
docker-compose.yml
LICENSE
Makefile
README.md
```
