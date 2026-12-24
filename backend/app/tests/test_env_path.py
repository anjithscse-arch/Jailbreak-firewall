"""Tests for repo-root .env resolution and pytest isolation from local .env values."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import SettingsConfigDict

from app.config import REPO_ROOT_ENV_FILE, Settings, settings


def test_config_env_file_is_absolute_repo_root_dotenv():
    expected_root = Path(__file__).resolve().parent.parent.parent.parent
    expected_env = expected_root / ".env"

    assert REPO_ROOT_ENV_FILE.is_absolute()
    assert REPO_ROOT_ENV_FILE == expected_env
    assert Path(Settings.model_config["env_file"]) == expected_env


def test_absolute_env_file_loads_regardless_of_cwd(tmp_path, monkeypatch):
    fake_env = tmp_path / ".env"
    fake_env.write_text("REVIEW_THRESHOLD=0.73\nLLM_PROVIDER=ollama\n", encoding="utf-8")
    subdir = tmp_path / "backend"
    subdir.mkdir()

    class _ScopedSettings(Settings):
        model_config = SettingsConfigDict(
            env_file=fake_env.resolve(),
            env_file_encoding="utf-8",
            case_sensitive=False,
            extra="ignore",
        )

    # Clear matching env vars so values can only come from fake_env.
    monkeypatch.delenv("REVIEW_THRESHOLD", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    for cwd in (tmp_path, subdir):
        monkeypatch.chdir(cwd)
        loaded = _ScopedSettings()
        assert loaded.REVIEW_THRESHOLD == 0.73
        assert loaded.LLM_PROVIDER == "ollama"


def test_pytest_global_settings_do_not_depend_on_dotenv():
    baseline = Settings(_env_file=None)
    for field_name in Settings.model_fields:
        assert getattr(settings, field_name) == getattr(baseline, field_name), (
            f"settings.{field_name} differed from _env_file=None baseline"
        )
