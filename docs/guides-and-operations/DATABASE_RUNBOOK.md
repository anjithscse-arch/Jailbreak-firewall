# Database Operations Runbook

Plain-language guide for operating, backing up, migrating, and troubleshooting the PI_fireWall database. Commands use Windows PowerShell from the repository root (`c:\Users\Anjith S\Desktop\PI_fireWall`) alongside their `Makefile` equivalents.

---

## 1. What the Database Is and Where It Lives
- **Engine:** SQLite 3 (WAL mode, `foreign_keys=ON`, `synchronous=NORMAL`, `busy_timeout=5000 ms`, driver timeout `15 s`).
- **File path:** `backend/firewall.db` (relative `DATABASE_URL=sqlite:///./firewall.db` always resolves against `backend/`, regardless of your working directory).
- **WAL sidecars:** While running, SQLite creates `backend/firewall.db-wal` and `backend/firewall.db-shm` next to the DB. Both are gitignored. Never delete them while the app is running.
- **Tables:** `users`, `detection_rules`, `prompt_records`, `detection_events` (FK `ON DELETE CASCADE` to `prompt_records.request_id`), `model_metadata` (single-active partial unique index), `dataset_records`, and `alembic_version`.
- **Archived legacy DBs:** Old stale seed copies live in `archive/legacy_db/` with `MANIFEST.txt` (gitignored).

---

## 2. Start and Stop
- **Start (PowerShell):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
  ```
  *Makefile:* `make run-backend`
- **Stop:** Press **`Ctrl+C`** so FastAPI's shutdown hook runs `shutdown_database()` (`PRAGMA wal_checkpoint(TRUNCATE)` + `engine.dispose()`), cleanly removing `-wal`/`-shm`. **Never force-kill (`Stop-Process -Force` / Task Manager)** unless the process is hung.

---

## 3. Migrations (Alembic)
**Golden rule:** Never edit an already-applied migration (`0001`, `0002`, `0003`, ...). Always add a new revision.

- **Check current revision:**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m alembic current
  ```
  *Makefile:* `make db-current`
- **Upgrade to latest head:**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m alembic upgrade head
  ```
  *Makefile:* `make migrate`
- **Create a new revision after model changes:**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe change"
  ```
  *Makefile:* `make db-revision m="describe change"`
- **Check for schema drift:**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m alembic check
  ```

*(Migrations also run automatically once during FastAPI startup.)*

---

## 4. Backups and Restore
**Never copy `backend/firewall.db` by hand while the app is running.** Always use the SQLite backup API wrapper:

- **Create a verified backup (stored in `backups/`):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\db_backup.py --label manual
  ```
  *Makefile:* `make db-backup`
- **Verify an existing backup (integrity + known Alembic revision):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\db_backup.py --check ..\backups\<file>.db
  ```
  *Makefile:* `make db-backup-check file=../backups/<file>.db`
- **Rotation policy:** Only `manual` and `scheduled` backups rotate automatically (default `BACKUP_KEEP=14`). Safety backups starting with `pre_` (`pre_module*`, `pre_live_migration`, `pre_prune`) are **never** auto-deleted.
- **Restore a backup:**
  1. Stop the backend cleanly (`Ctrl+C`).
  2. Copy the chosen verified `.db` backup over `backend/firewall.db`.
  3. Delete any leftover `backend/firewall.db-wal` and `backend/firewall.db-shm` files.
  4. Start the backend and run the health check (Section 5).

---

## 5. Health Check
- **Run read-only health report:**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\db_health_report.py
  ```
  *Makefile:* `make db-check`
- **How to read results:**
  - `PASS`: check succeeded.
  - `WARN`: non-fatal notice. Expected known warning: **`llm_called_null_model: count=7`** (pre-Module 4 historical rows where `llm_called=1` had `llm_model=NULL`).
  - `FAIL`: exit code `1` — investigate immediately (e.g., not at Alembic head, FK violations, orphan events, multiple active models, invalid CHECK values, or legacy sentinel).
  - `INFO`: counts and timestamp ranges (no failure).
- **Live HTTP readiness:** `GET /api/health/components` reports `dialect`, `journal_mode`, and `migration_head_ok` without exposing URLs or credentials.

---

## 6. Log Pruning (Opt-In)
Log pruning is disabled by default (`LOG_RETENTION_DAYS=0`). Always run a **dry-run** first:

- **Dry-run (deletes nothing):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\db_prune_logs.py --days 30
  ```
- **Apply (automatically creates a `pre_prune` backup first, deletes in batches of 500 with FK cascade, checks 0 orphans):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\db_prune_logs.py --days 30 --apply
  ```
  Never touches `users`, `detection_rules`, `model_metadata`, or `dataset_records`.

---

## 7. Admin Password & Production Settings
- **Rotate the admin password interactively (never echoes password):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m app.seed.set_admin_password
  ```
  Requires 12–72 UTF-8 bytes (bcrypt limit) and prints only `password updated`.
- **Key production environment variables (set in `.env`; never commit `.env`):**
  - `ENVIRONMENT=production` (or `prod`)
  - `DEBUG=false`
  - `JWT_SECRET_KEY` — strong random secret, >= 32 chars, >= 12 unique chars, no placeholders. Generate with:
    ```powershell
    python -c "import secrets; print(secrets.token_urlsafe(48))"
    ```
  - `ADMIN_PASSWORD` — required in production (12–72 UTF-8 bytes); app refuses to start if the default dev password is still stored in DB.
  - `SEED_ON_STARTUP=true` — runs idempotent seeding once inside FastAPI lifespan (set `false` to skip seeding while still applying migrations).

---

## 8. Continuous Learning (Gated & Versioned)
- **What it does:** Retrains the **10-class TF-IDF + LogisticRegression** model (`backend/app/ml/artifacts/`) using `prompts.csv` (train/val), `jailbreaktracer_benchmark.csv` (train only), and eligible complete logged DB samples (`BOTH`-detected or expert-rule `RULE_ENGINE` blocks, and clean low-risk `ALLOW`s; never truncated/redacted/`REVIEW`/`SESSION`).
- **What it does NOT touch:** The **binary Layer 2 decision model** in `backend/app/ml/artifacts_binary/` is never modified.
- **Dry-run (inspect counts and leakage removal; writes nothing):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\continuous_learning_run.py --dry-run
  ```
  *Makefile:* `make learn-dry-run`
- **Promote run (trains candidate into `backend/app/ml/artifacts_versions/<version>/`):**
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe scripts\continuous_learning_run.py --promote
  ```
- **Quality gate:** Candidate promotes only if holdout `macro_f1` and `benign_recall` stay within `tolerance=0.01` of the active model **AND** within `baseline_tolerance=0.03` of the frozen `backend/app/ml/artifacts_versions/BASELINE.json` floor. On pass: archive previous → atomic copy → register in DB → reload. On fail: serving files and DB stay untouched.
- **Rollback:** Call `POST /api/models/rollback/{version}` (admin JWT required) to restore an archived version folder, re-activate it in `model_metadata`, and reload the predictor.

---

## 9. Rollback of a Bad Migration
1. Stop the backend (`Ctrl+C`).
2. Restore the latest `backups/firewall_*_pre_*.db` backup created before the migration (follow Section 4 restore steps, including deleting `-wal`/`-shm`).
3. Verify with `make db-check` and `make db-current`.
4. Fix the schema issue by creating a new forward migration (or reverting code before restarting).

---

## 10. Known Limitations
- **Single-node SQLite:** Designed for single-instance deployment. Concurrent multi-host scaling requires moving to PostgreSQL.
- **PostgreSQL compatibility note:** Migration `0003_model_registry.py` uses `WHERE active = 1` in raw SQL queries; boolean comparisons should be updated before running `0003` against PostgreSQL.
- **No human-in-the-loop review yet:** Continuous learning relies on automated eligibility filters rather than manual analyst labeling.
- **Small synthetic holdout:** The fixed multiclass holdout (`prompts.csv` test + `evaluation_prompts.csv`, 260 rows) is relatively small and synthetic, so gate metrics should be interpreted accordingly.
