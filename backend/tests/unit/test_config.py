import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    "url, expected",
    [
        ("postgres://u:p@h:5432/db", "postgresql+asyncpg://u:p@h:5432/db"),
        ("postgresql://u:p@h:5432/db", "postgresql+asyncpg://u:p@h:5432/db"),
        ("postgresql+asyncpg://u:p@h:5432/db", "postgresql+asyncpg://u:p@h:5432/db"),
    ],
)
def test_async_database_url_normalises_driver(url, expected):
    assert Settings(_env_file=None, DATABASE_URL=url).async_database_url == expected


def test_redis_url_with_and_without_password():
    assert Settings(_env_file=None, REDIS_HOST="r", REDIS_PORT=1).redis_url == "redis://r:1/0"
    with_pw = Settings(_env_file=None, REDIS_HOST="r", REDIS_PORT=1, REDIS_PASSWORD="pw")
    assert with_pw.redis_url == "redis://:pw@r:1/0"
    assert with_pw.celery_broker_url == with_pw.redis_url


def test_gemini_model_has_a_default(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    assert Settings(_env_file=None).GEMINI_MODEL == "gemini-3.5-flash"


def test_gemini_model_can_be_overridden_by_env(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    assert Settings(_env_file=None).GEMINI_MODEL == "gemini-3.5-flash-lite"
