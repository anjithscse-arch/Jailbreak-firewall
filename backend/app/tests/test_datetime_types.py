"""Tests for Module 2b UTCDateTime SQLAlchemy TypeDecorator and timezone-aware API/query behavior."""

import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import Column, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from app.db_types import UTCDateTime
from app.models.prompt_record import PromptRecord


_TempBase = declarative_base()


class _DTItem(_TempBase):
    __tablename__ = "dt_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    label = Column(String(64), nullable=False)
    ts = Column(UTCDateTime, nullable=True)


def _make_temp_session(tmp_path: Path):
    db_path = tmp_path / "dt_test.db"
    engine = create_engine(
        f"sqlite:///{db_path.resolve().as_posix()}",
        connect_args={"check_same_thread": False},
    )
    _TempBase.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return db_path, engine, SessionLocal


def _has_utc_offset(iso_str: str) -> bool:
    return iso_str.endswith("Z") or iso_str.endswith("+00:00")


def test_aware_utc_round_trips_same_instant(tmp_path):
    _, engine, SessionLocal = _make_temp_session(tmp_path)
    try:
        dt = datetime(2026, 12, 19, 10, 15, 30, 123456, tzinfo=timezone.utc)
        with SessionLocal() as db:
            db.add(_DTItem(label="utc", ts=dt))
            db.commit()
        with SessionLocal() as db:
            got = db.query(_DTItem).filter_by(label="utc").one().ts
        assert got is not None
        assert got.tzinfo == timezone.utc
        assert got == dt
    finally:
        engine.dispose()


def test_aware_non_utc_converts_and_stores_utc_wall_clock(tmp_path):
    db_path, engine, SessionLocal = _make_temp_session(tmp_path)
    try:
        ist = timezone(timedelta(hours=5, minutes=30))
        dt_ist = datetime(2026, 12, 19, 15, 30, 45, 500000, tzinfo=ist)
        expected_utc = datetime(2026, 12, 19, 10, 0, 45, 500000, tzinfo=timezone.utc)

        with SessionLocal() as db:
            db.add(_DTItem(label="ist", ts=dt_ist))
            db.commit()

        # Verify raw SQLite storage is naive UTC wall clock.
        con = sqlite3.connect(str(db_path))
        try:
            raw = con.execute("SELECT ts FROM dt_items WHERE label='ist'").fetchone()[0]
        finally:
            con.close()
        assert raw == "2026-12-19 10:00:45.500000"

        with SessionLocal() as db:
            got = db.query(_DTItem).filter_by(label="ist").one().ts
        assert got.tzinfo == timezone.utc
        assert got == expected_utc
        assert got == dt_ist
    finally:
        engine.dispose()


def test_naive_round_trips_as_aware_utc_same_wall_clock(tmp_path):
    _, engine, SessionLocal = _make_temp_session(tmp_path)
    try:
        naive = datetime(2026, 12, 19, 10, 0, 0, 0)
        with SessionLocal() as db:
            db.add(_DTItem(label="naive", ts=naive))
            db.commit()
        with SessionLocal() as db:
            got = db.query(_DTItem).filter_by(label="naive").one().ts
        assert got.tzinfo == timezone.utc
        assert got.replace(tzinfo=None) == naive
    finally:
        engine.dispose()


def test_none_round_trips_as_none(tmp_path):
    _, engine, SessionLocal = _make_temp_session(tmp_path)
    try:
        with SessionLocal() as db:
            db.add(_DTItem(label="none", ts=None))
            db.commit()
        with SessionLocal() as db:
            got = db.query(_DTItem).filter_by(label="none").one().ts
        assert got is None
    finally:
        engine.dispose()


def test_legacy_raw_sqlite_string_reads_as_aware_utc(tmp_path):
    db_path, engine, SessionLocal = _make_temp_session(tmp_path)
    try:
        con = sqlite3.connect(str(db_path))
        try:
            con.execute(
                "INSERT INTO dt_items (label, ts) VALUES (?, ?)",
                ("legacy", "2026-12-19 10:00:00.000000"),
            )
            con.commit()
        finally:
            con.close()

        with SessionLocal() as db:
            got = db.query(_DTItem).filter_by(label="legacy").one().ts
        assert got == datetime(2026, 12, 19, 10, 0, 0, tzinfo=timezone.utc)
        assert got.tzinfo == timezone.utc
    finally:
        engine.dispose()


def test_api_logs_created_at_includes_utc_offset(client, auth_headers):
    analyze_res = client.post(
        "/api/firewall/analyze",
        json={"prompt": "Explain merge sort."},
    )
    assert analyze_res.status_code == 200
    request_id = analyze_res.json()["request_id"]

    logs_res = client.get("/api/logs?page_size=20", headers=auth_headers)
    assert logs_res.status_code == 200
    items = logs_res.json()["data"]["items"]
    match = next(item for item in items if item["request_id"] == request_id)
    assert _has_utc_offset(match["created_at"]), match["created_at"]

    detail_res = client.get(f"/api/logs/{request_id}", headers=auth_headers)
    assert detail_res.status_code == 200
    assert _has_utc_offset(detail_res.json()["data"]["created_at"])

    # Confirm other resource endpoints also emit UTC offsets when records exist.
    for path, field in (
        ("/api/rules", "created_at"),
        ("/api/rules", "updated_at"),
    ):
        res = client.get(path)
        assert res.status_code == 200
        rows = res.json()["data"]
        assert rows
        assert _has_utc_offset(rows[0][field]), f"{path}.{field}={rows[0][field]}"


def test_api_logs_start_date_naive_and_aware_return_same_result(client, db_session, auth_headers):
    req_old = "req-dt-old"
    req_new = "req-dt-new"
    try:
        rec_old = PromptRecord(
            request_id=req_old,
            original_prompt_hash="h-dt-old",
            redacted_prompt="old prompt",
            prompt_length=10,
            decision="ALLOW",
            attack_category="BENIGN",
            confidence=0.9,
            risk_score=0.1,
            detected_by="NONE",
            processing_time_ms=1.0,
            llm_called=False,
            created_at=datetime(2026, 12, 19, 8, 0, 0, tzinfo=timezone.utc),
        )
        rec_new = PromptRecord(
            request_id=req_new,
            original_prompt_hash="h-dt-new",
            redacted_prompt="new prompt",
            prompt_length=10,
            decision="ALLOW",
            attack_category="BENIGN",
            confidence=0.9,
            risk_score=0.1,
            detected_by="NONE",
            processing_time_ms=1.0,
            llm_called=False,
            created_at=datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc),
        )
        db_session.add_all([rec_old, rec_new])
        db_session.commit()

        naive_res = client.get(
            "/api/logs",
            params={
                "search": "prompt",
                "start_date": "2026-12-19T10:00:00",
                "end_date": "2026-12-19T13:00:00",
            },
            headers=auth_headers,
        )
        aware_res = client.get(
            "/api/logs",
            params={
                "search": "prompt",
                "start_date": "2026-12-19T10:00:00Z",
                "end_date": "2026-12-19T13:00:00+00:00",
            },
            headers=auth_headers,
        )
        offset_res = client.get(
            "/api/logs",
            params={
                "search": "prompt",
                "start_date": "2026-12-19T15:30:00+05:30",
                "end_date": "2026-12-19T18:30:00+05:30",
            },
            headers=auth_headers,
        )

        assert naive_res.status_code == 200
        assert aware_res.status_code == 200
        assert offset_res.status_code == 200

        naive_ids = [i["request_id"] for i in naive_res.json()["data"]["items"]]
        aware_ids = [i["request_id"] for i in aware_res.json()["data"]["items"]]
        offset_ids = [i["request_id"] for i in offset_res.json()["data"]["items"]]

        assert naive_ids == [req_new]
        assert aware_ids == [req_new]
        assert offset_ids == [req_new]
    finally:
        db_session.query(PromptRecord).filter(PromptRecord.request_id.in_([req_old, req_new])).delete(synchronize_session=False)
        db_session.commit()


def test_metrics_timeline_handles_aware_utc_records(db_session):
    from app.services.metrics_service import metrics_service

    now_utc = datetime.now(timezone.utc)
    rec = PromptRecord(
        request_id="req-dt-timeline",
        original_prompt_hash="h-dt-tl",
        redacted_prompt="timeline check",
        prompt_length=14,
        decision="ALLOW",
        attack_category="BENIGN",
        confidence=0.9,
        risk_score=0.1,
        detected_by="NONE",
        processing_time_ms=5.0,
        llm_called=False,
        created_at=now_utc - timedelta(minutes=30),
    )
    db_session.add(rec)
    db_session.commit()
    try:
        timeline = metrics_service.get_timeline(db_session, hours=24)
        assert isinstance(timeline, list)
        assert len(timeline) == 24
        assert sum(b["total"] for b in timeline) >= 1
    finally:
        db_session.query(PromptRecord).filter_by(request_id="req-dt-timeline").delete()
        db_session.commit()
