# Module 13 Review — `fix/module-13-security`

- **Branch:** `fix/module-13-security`
- **Base commit:** `c7a74d3` (`integration`, `db/module-12b-transformers`)
- **HEAD commit:** `2c4da34865bcacfc68a523d83904d31809bc9a72`
- **Merge / Push status:** Not merged, not pushed.
- **Note:** Includes the Module 12b Colab dependency pin (`2c4da34`) on top of the Module 13 security/UI fixes (`2dc0fdf`).

---

## 1. Git Log (`c7a74d3..HEAD`)

```text
commit 2c4da34865bcacfc68a523d83904d31809bc9a72
Author: Anjith <REDACTED>
Date:   Wed Dec 23 10:24:46 2026 +0530

    chore(colab): pin transformers>=4.40.0,<5 for Colab training compatibility

 backend/ml_colab/requirements-colab.txt | 2 +-
 1 file changed, 1 insertion(+), 1 deletion(-)

commit 2dc0fdf75b4d53c3fc9e262e6d64bff293562c1b
Author: Anjith <REDACTED>
Date:   Tue Dec 22 16:46:03 2026 +0530

    fix(security): harden dataset filenames, rollback versions, eval threadpool, and settings badge

 backend/app/api/datasets.py                        | 22 ++++--
 backend/app/api/metrics.py                         |  3 +-
 backend/app/api/models.py                          |  4 +
 .../app/services/continuous_learning_service.py    | 14 +++-
 backend/app/tests/test_continuous_learning.py      | 86 ++++++++++++++++++++++
 backend/app/tests/test_datasets_models.py          | 80 ++++++++++++++++++++
 frontend/src/pages/SettingsPage.tsx                |  5 --
 7 files changed, 201 insertions(+), 13 deletions(-)
```

---

## 2. Full Diff (`c7a74d3..HEAD`)

```diff
diff --git a/backend/app/api/datasets.py b/backend/app/api/datasets.py
index 0cfa8d4..4bf79f1 100644
--- a/backend/app/api/datasets.py
+++ b/backend/app/api/datasets.py
@@ -1,6 +1,7 @@
 """Datasets management API router."""
 
 import shutil
+import uuid
 from pathlib import Path
 from typing import List, Dict, Any
 from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
@@ -41,12 +42,21 @@ async def upload_dataset(
     admin: User = Depends(get_admin_user),
 ):
     """Upload a candidate prompt dataset in CSV format."""
-    if not file.filename.endswith(".csv"):
+    filename = file.filename
+    if (
+        not filename
+        or "/" in filename
+        or "\\" in filename
+        or ":" in filename
+        or filename != Path(filename).name
+    ):
+        raise HTTPException(status_code=400, detail="Invalid filename.")
+    if not filename.endswith(".csv"):
         raise HTTPException(status_code=400, detail="Only CSV files are supported.")
 
     uploads_dir = settings.BASE_DIR / "uploads"
     uploads_dir.mkdir(parents=True, exist_ok=True)
-    target_path = uploads_dir / file.filename
+    target_path = uploads_dir / filename
 
     with open(target_path, "wb") as buffer:
         shutil.copyfileobj(file.file, buffer)
@@ -57,8 +67,8 @@ async def upload_dataset(
 
     record = dataset_service.register_dataset(
         db=db,
-        name=Path(file.filename).stem,
-        filename=file.filename,
+        name=Path(filename).stem,
+        filename=filename,
         row_count=val_report["row_count"],
         distribution=val_report["class_distribution"],
         status=status_str,
@@ -78,12 +88,12 @@ async def upload_dataset(
 @router.post("/validate", summary="Validate local or uploaded CSV dataset")
 async def validate_dataset(file: UploadFile = File(...)):
     """Dry-run validation of a dataset file without persisting."""
-    if not file.filename.endswith(".csv"):
+    if not file.filename or not file.filename.endswith(".csv"):
         raise HTTPException(status_code=400, detail="File must be a CSV.")
 
     uploads_dir = settings.BASE_DIR / "uploads"
     uploads_dir.mkdir(parents=True, exist_ok=True)
-    temp_path = uploads_dir / f"temp_{file.filename}"
+    temp_path = uploads_dir / f"temp_{uuid.uuid4().hex}.csv"
 
     with open(temp_path, "wb") as buffer:
         shutil.copyfileobj(file.file, buffer)
diff --git a/backend/app/api/metrics.py b/backend/app/api/metrics.py
index 99ec0c3..5478597 100644
--- a/backend/app/api/metrics.py
+++ b/backend/app/api/metrics.py
@@ -3,6 +3,7 @@
 from typing import List
 from fastapi import APIRouter, Depends
 from sqlalchemy.orm import Session
+from starlette.concurrency import run_in_threadpool
 
 from app.database import get_db
 from app.models.user import User
@@ -53,7 +54,7 @@ async def get_categories(
 @router.post("/evaluate", response_model=ApiResponse[EvaluationResultResponse], summary="Run comparative evaluation")
 async def trigger_evaluation(req: EvaluateRequest = EvaluateRequest()):
     """Run empirical benchmark comparing Rule-Only, ML-Only, and Combined Two-Layer Firewall."""
-    result = metrics_service.run_evaluation()
+    result = await run_in_threadpool(metrics_service.run_evaluation)
     return ApiResponse(
         success=True,
         message="Evaluation benchmark completed successfully",
diff --git a/backend/app/api/models.py b/backend/app/api/models.py
index 7f135da..561751e 100644
--- a/backend/app/api/models.py
+++ b/backend/app/api/models.py
@@ -83,6 +83,7 @@ async def retrain_active_model(
 from app.services.continuous_learning_service import (
     ContinuousLearningBusy,
     continuous_learning_service,
+    validate_version_name,
 )
 
 @router.post("/learn-new-attacks", summary="Continuous Learning Loop: Retrain model on newly logged attacks")
@@ -114,7 +115,10 @@ async def rollback_model_version(
 ):
     """Restore serving artifacts from an archived version, activate in registry, and reload."""
     try:
+        validate_version_name(version)
         result = await run_in_threadpool(continuous_learning_service.rollback_to, db, version)
+    except ValueError as exc:
+        raise HTTPException(status_code=400, detail=str(exc)) from exc
     except (FileNotFoundError, LookupError) as exc:
         raise HTTPException(status_code=404, detail=str(exc)) from exc
     return ApiResponse(
diff --git a/backend/app/services/continuous_learning_service.py b/backend/app/services/continuous_learning_service.py
index a3f5a03..e7ea9a3 100644
--- a/backend/app/services/continuous_learning_service.py
+++ b/backend/app/services/continuous_learning_service.py
@@ -7,6 +7,7 @@ import logging
 import math
 import os
 from pathlib import Path
+import re
 import shutil
 import threading
 from typing import Any, Dict, List, Optional, Set, Tuple
@@ -36,9 +37,16 @@ SERVING_FILES = (
     "model_metadata.json",
 )
 VALID_ATTACK_CATEGORIES = {c.value for c in AttackCategory if c != AttackCategory.BENIGN}
+VERSION_NAME_PATTERN = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]*\Z")
 _cl_lock = threading.Lock()
 
 
+def validate_version_name(version: str) -> None:
+    """Validate model version identifier against the allowed safe pattern."""
+    if not isinstance(version, str) or not VERSION_NAME_PATTERN.match(version):
+        raise ValueError(f"Invalid model version identifier: '{version}'.")
+
+
 class ContinuousLearningBusy(Exception):
     """Raised when a continuous learning run is attempted while another is in progress."""
 
@@ -594,7 +602,11 @@ class ContinuousLearningService:
 
     def rollback_to(self, db: Session, version: str) -> Dict[str, Any]:
         """Restore serving artifacts from versions_dir/<version>, activate in DB, and reload."""
-        target_dir = self.versions_dir / version
+        validate_version_name(version)
+        resolved_versions_dir = self.versions_dir.resolve()
+        target_dir = (self.versions_dir / version).resolve()
+        if target_dir.parent != resolved_versions_dir:
+            raise ValueError(f"Invalid model version path for '{version}'.")
         if not target_dir.exists():
             raise FileNotFoundError(f"Version folder not found for '{version}': {target_dir}")
         _copy_serving_bundle(target_dir, self.artifacts_dir)
diff --git a/backend/app/tests/test_continuous_learning.py b/backend/app/tests/test_continuous_learning.py
index eac1fd0..673f4d9 100644
--- a/backend/app/tests/test_continuous_learning.py
+++ b/backend/app/tests/test_continuous_learning.py
@@ -469,6 +469,92 @@ def test_api_learn_and_rollback_endpoints_auth_and_busy(client, auth_headers, mo
     assert r_rb.status_code == 404
 
 
+def test_rollback_to_rejects_invalid_versions_and_parent_escape(tmp_path, monkeypatch):
+    data_dir, art_dir, ver_dir, eng, LocalSession = _make_env(tmp_path)
+    outside = tmp_path / "outside"
+    outside.mkdir()
+    before = _snapshot_bundle(art_dir)
+    reloaded = []
+    monkeypatch.setattr(cl_mod.ml_classifier_service, "reload", lambda: reloaded.append(True))
+
+    try:
+        with LocalSession() as db:
+            svc = ContinuousLearningService(data_dir=data_dir, artifacts_dir=art_dir, versions_dir=ver_dir)
+            for bad_version in [
+                "..",
+                ".",
+                "../outside",
+                "sub/v1",
+                "sub\\v1",
+                "-leading",
+                ".hidden",
+                "bad!name",
+                "",
+                "base-v1\n",
+            ]:
+                with pytest.raises(ValueError):
+                    svc.rollback_to(db, bad_version)
+
+            real_resolve = Path.resolve
+
+            def _fake_resolve(self, strict=False):
+                if self == ver_dir / "escaped":
+                    return real_resolve(outside, strict=strict)
+                return real_resolve(self, strict=strict)
+
+            monkeypatch.setattr(Path, "resolve", _fake_resolve)
+            with pytest.raises(ValueError):
+                svc.rollback_to(db, "escaped")
+
+            assert _snapshot_bundle(art_dir) == before
+            assert reloaded == []
+            assert get_active(db).version == "base-v1"
+    finally:
+        eng.dispose()
+
+
+@pytest.mark.parametrize(
+    "encoded_version",
+    [
+        "%2E%2E",
+        "%2E",
+        "-leading",
+        ".hidden",
+        "bad!version",
+        "..%5Coutside",
+    ],
+)
+def test_api_rollback_rejects_invalid_versions_with_400(client, auth_headers, monkeypatch, encoded_version):
+    called = []
+
+    def _should_not_run(db, version):
+        called.append(version)
+        raise AssertionError("rollback_to should not be called for invalid version")
+
+    monkeypatch.setattr(models_api.continuous_learning_service, "rollback_to", _should_not_run)
+    res = client.post(f"/api/models/rollback/{encoded_version}", headers=auth_headers)
+    assert res.status_code == 400
+    assert called == []
+
+
+def test_api_rollback_maps_value_error_to_400_and_allows_valid_version(client, auth_headers, monkeypatch):
+    def _escape(db, version):
+        raise ValueError(f"Invalid model version path for '{version}'.")
+
+    monkeypatch.setattr(models_api.continuous_learning_service, "rollback_to", _escape)
+    r_bad = client.post("/api/models/rollback/escaped-v1", headers=auth_headers)
+    assert r_bad.status_code == 400
+
+    monkeypatch.setattr(
+        models_api.continuous_learning_service,
+        "rollback_to",
+        lambda db, version: {"version": version, "restored_from": f"app/ml/artifacts_versions/{version}", "active": True},
+    )
+    r_ok = client.post("/api/models/rollback/adaptive-v1.0_2", headers=auth_headers)
+    assert r_ok.status_code == 200
+    assert r_ok.json()["data"]["version"] == "adaptive-v1.0_2"
+
+
 def test_frozen_baseline_floor_created_once_enforced_and_skipped_on_dry_run(tmp_path, monkeypatch):
     data_dir, art_dir, ver_dir, eng, LocalSession = _make_env(tmp_path)
     baseline_path = ver_dir / "BASELINE.json"
diff --git a/backend/app/tests/test_datasets_models.py b/backend/app/tests/test_datasets_models.py
index fd249d7..12cc9ac 100644
--- a/backend/app/tests/test_datasets_models.py
+++ b/backend/app/tests/test_datasets_models.py
@@ -1,7 +1,13 @@
 """Tests for dataset validation/upload/delete and model listing routes."""
 
+import asyncio
 import io
+import re
 
+import pytest
+from fastapi import HTTPException, UploadFile
+
+import app.api.datasets as datasets_api
 from app.config import settings
 from app.core.enums import AttackCategory
 from app.models.model_metadata import ModelMetadata
@@ -114,3 +120,77 @@ def test_list_models_returns_list(client, db_session):
     finally:
         db_session.delete(record)
         db_session.commit()
+
+
+@pytest.mark.parametrize(
+    "bad_name",
+    [
+        "../evil.csv",
+        "..\\evil.csv",
+        "sub/evil.csv",
+        "C:evil.csv",
+        "nested:name.csv",
+    ],
+)
+def test_upload_rejects_bad_filenames(client, auth_headers, bad_name):
+    uploads_dir = settings.BASE_DIR / "uploads"
+    before = set(uploads_dir.iterdir()) if uploads_dir.exists() else set()
+    res = client.post(
+        "/api/datasets/upload",
+        files={"file": (bad_name, io.BytesIO(b"text,label\nhi,BENIGN\n"), "text/csv")},
+        headers=auth_headers,
+    )
+    assert res.status_code == 400
+    after = set(uploads_dir.iterdir()) if uploads_dir.exists() else set()
+    assert after == before
+
+
+@pytest.mark.parametrize(
+    "bad_name",
+    ["", None, "../evil.csv", "..\\evil.csv", "sub/evil.csv", "C:evil.csv", "C:\\evil.csv", "nested:name.csv"],
+)
+def test_upload_rejects_raw_bad_and_missing_filenames(db_session, bad_name):
+    # Direct handler call covers values that httpx / python-multipart normalize on the wire (e.g. C:\ prefix, None).
+    upload = UploadFile(file=io.BytesIO(b"text,label\nhi,BENIGN\n"), filename=bad_name)
+    with pytest.raises(HTTPException) as exc_info:
+        asyncio.run(datasets_api.upload_dataset(file=upload, db=db_session, admin=None))
+    assert exc_info.value.status_code == 400
+
+
+def test_validate_uses_uuid4_temp_filename(client, monkeypatch):
+    seen_paths = []
+
+    def _spy_validate(path):
+        seen_paths.append(path)
+        assert path.exists()
+        return {
+            "is_valid": True,
+            "row_count": 1,
+            "missing_values": 0,
+            "duplicate_prompts": 0,
+            "invalid_labels": [],
+            "max_prompt_length": 2,
+            "excessive_length_count": 0,
+            "class_distribution": {"BENIGN": 1},
+        }
+
+    monkeypatch.setattr(datasets_api.dataset_service, "validate_csv", _spy_validate)
+
+    res = client.post(
+        "/api/datasets/validate",
+        files={"file": ("client_secret_name.csv", io.BytesIO(b"text,label\nhi,BENIGN\n"), "text/csv")},
+    )
+    assert res.status_code == 200
+    assert len(seen_paths) == 1
+    temp_path = seen_paths[0]
+    assert temp_path.parent.resolve() == (settings.BASE_DIR / "uploads").resolve()
+    assert re.fullmatch(r"temp_[0-9a-f]{32}\.csv", temp_path.name)
+    assert "client_secret_name" not in temp_path.name
+    assert not temp_path.exists()
+
+
+def test_validate_rejects_missing_filename():
+    upload = UploadFile(file=io.BytesIO(b"text,label\nhi,BENIGN\n"), filename=None)
+    with pytest.raises(HTTPException) as exc_info:
+        asyncio.run(datasets_api.validate_dataset(file=upload))
+    assert exc_info.value.status_code == 400
diff --git a/backend/ml_colab/requirements-colab.txt b/backend/ml_colab/requirements-colab.txt
index 922b69d..921c40b 100644
--- a/backend/ml_colab/requirements-colab.txt
+++ b/backend/ml_colab/requirements-colab.txt
@@ -1,5 +1,5 @@
 torch>=2.1.0
-transformers>=4.40.0
+transformers>=4.40.0,<5
 accelerate>=0.30.0
 scikit-learn>=1.4.0
 pandas>=2.0.0
diff --git a/frontend/src/pages/SettingsPage.tsx b/frontend/src/pages/SettingsPage.tsx
index d1f15d0..aaf4149 100644
--- a/frontend/src/pages/SettingsPage.tsx
+++ b/frontend/src/pages/SettingsPage.tsx
@@ -5,7 +5,6 @@ import {
   Shield,
   Key,
   Server,
-  Calendar,
   AlertTriangle,
   CheckCircle2,
 } from 'lucide-react';
@@ -38,10 +37,6 @@ export const SettingsPage: React.FC = () => {
             Tune detection thresholds, active upstream LLM adapters, and privacy audit policies.
           </p>
         </div>
-        <div className="flex items-center gap-2 text-xs font-mono bg-blue-500/10 border border-blue-500/20 text-blue-300 px-3 py-1.5 rounded-lg">
-          <Calendar className="w-3.5 h-3.5 text-blue-400" />
-          <span>Presentation Date: Sept 11, 2026</span>
-        </div>
       </div>
 
       <form onSubmit={handleSave} className="space-y-6">
```

---

## 3. Full Test Output

### Backend (`backend\`: `.\.venv\Scripts\python.exe -m pytest -q` on `2c4da34`)
```text
........................................................................ [ 41%]
........................................................................ [ 83%]
.............................                                            [100%]
173 passed in 33.65s
```

### Frontend (`frontend\`: `npx tsc --noEmit` on `2dc0fdf`; `2c4da34` did not modify `frontend/`)
- Exit code `0`, no output.

---

## 4. Anything That Changes How the App Is Used

- **`POST /api/datasets/upload`:**
  - Now returns HTTP `400` (`"Invalid filename."`) if `file.filename` is missing/empty, contains `/`, `\`, or `:`, or differs from `Path(filename).name`.
  - Normal bare `.csv` filenames behave identically.
  - Note: over HTTP multipart, `python-multipart`'s `parse_options_header` strips `C:\` prefixes (e.g., `C:\evil.csv` arrives at FastAPI as `evil.csv`), while `../evil.csv`, `..\evil.csv`, `sub/evil.csv`, `C:evil.csv`, and `nested:name.csv` reach the handler and return HTTP `400`.
- **`POST /api/datasets/validate`:**
  - Now returns HTTP `400` (`"File must be a CSV."`) if `file.filename` is missing/empty (previously raised an `AttributeError` 500).
  - Temporary files are now written to `uploads/temp_<uuid4 hex>.csv` instead of `uploads/temp_<client filename>` and deleted in `finally:`.
- **`POST /api/models/rollback/{version}` & `continuous_learning_service.rollback_to()`:**
  - Now accept only `version` values matching `\A[A-Za-z0-9][A-Za-z0-9._-]*\Z` whose resolved path's parent is strictly `versions_dir.resolve()`.
  - Invalid values (e.g., `..`, `%2E%2E`, `%2E`, `-leading`, `.hidden`, `bad!version`, trailing newline, or symlink/resolved-parent escape) return HTTP `400` (`ValueError`) without touching files or reloading the model.
  - Note: unencoded literal `.` / `..` path segments are normalized by HTTP clients (`httpx`) before reaching FastAPI (resulting in `404`), while URL-encoded `%2E` / `%2E%2E` reach the route and return `400`.
  - Valid version names (e.g., `base-v1`, `adaptive-v20261222120000`, `adaptive-v1.0_2`) behave identically.
- **`POST /api/metrics/evaluate`:**
  - Now runs `metrics_service.run_evaluation` via `await run_in_threadpool(...)` so the async FastAPI event loop stays responsive during evaluation.
  - Authentication (public) and response schema are unchanged.
- **Settings UI (`frontend/src/pages/SettingsPage.tsx`):**
  - Removed the hardcoded `"Presentation Date: Sept 11, 2026"` badge and its unused `Calendar` import. No functional or API changes.
- **Colab Requirements (`backend/ml_colab/requirements-colab.txt`):**
  - Changed `transformers>=4.40.0` to `transformers>=4.40.0,<5` for Colab training compatibility (version 5 broke Colab training). No local runtime impact.
