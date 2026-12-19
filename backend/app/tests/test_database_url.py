"""Tests for cwd-independent SQLite URL resolution and safe target logging."""

from pathlib import Path

from app.database import format_database_target, resolve_database_url


def test_relative_sqlite_url_independent_of_cwd(monkeypatch, tmp_path):
    base_dir = tmp_path / "backend"
    dir_a = tmp_path / "cwd_a"
    dir_b = tmp_path / "cwd_b"
    base_dir.mkdir()
    dir_a.mkdir()
    dir_b.mkdir()

    expected = f"sqlite:///{(base_dir / 'firewall.db').resolve().as_posix()}"

    monkeypatch.chdir(dir_a)
    resolved_a = resolve_database_url("sqlite:///./firewall.db", base_dir)

    monkeypatch.chdir(dir_b)
    resolved_b = resolve_database_url("sqlite:///./firewall.db", base_dir)

    assert resolved_a == expected
    assert resolved_b == expected


def test_absolute_sqlite_url_unchanged(tmp_path):
    base_dir = tmp_path / "backend"
    abs_file = (tmp_path / "custom" / "existing.db").resolve().as_posix()
    url = f"sqlite:///{abs_file}"
    assert resolve_database_url(url, base_dir) == url

    posix_abs = "sqlite:////var/lib/firewall/firewall.db"
    assert resolve_database_url(posix_abs, base_dir) == posix_abs


def test_sqlite_memory_and_empty_url_unchanged(tmp_path):
    base_dir = tmp_path / "backend"
    assert resolve_database_url("sqlite:///:memory:", base_dir) == "sqlite:///:memory:"
    assert resolve_database_url("sqlite://", base_dir) == "sqlite://"
    assert resolve_database_url("sqlite:///", base_dir) == "sqlite:///"


def test_postgresql_url_unchanged(tmp_path):
    base_dir = tmp_path / "backend"
    url = "postgresql://firewall_user:s3cr3t@postgres:5432/firewall_db"
    assert resolve_database_url(url, base_dir) == url


def test_format_database_target_hides_credentials(tmp_path):
    url = "postgresql://firewall_user:s3cr3t@postgres:5432/firewall_db"
    msg = format_database_target(url)
    assert "firewall_user" not in msg
    assert "s3cr3t" not in msg
    assert "dialect=postgresql" in msg
    assert "host=postgres" in msg
    assert "db=firewall_db" in msg

    sqlite_file = (tmp_path / "firewall.db").resolve()
    sqlite_msg = format_database_target(f"sqlite:///{sqlite_file.as_posix()}")
    assert sqlite_msg == f"Database target: dialect=sqlite path={sqlite_file}"


def test_app_engine_url_does_not_point_to_live_db():
    from sqlalchemy.engine import make_url
    from app.config import settings
    from app.database import RESOLVED_DATABASE_URL

    parsed = make_url(RESOLVED_DATABASE_URL)
    live_db = (settings.BASE_DIR / "firewall.db").resolve()
    assert parsed.database is not None
    assert Path(parsed.database).resolve() != live_db
