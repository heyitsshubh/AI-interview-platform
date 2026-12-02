"""
Test-wide setup. Runs before any `app` module is imported, because
app.core.config caches settings on first use.

- Points the app at a separate `*_test` database (never the real one).
- Uses a throwaway storage folder.
- Uses fake Gemini settings; integration tests also mock every Gemini call,
  so the suite never touches the network or your API quota.
"""
import os
import re
import tempfile


def _test_database_url() -> str:
    explicit = os.environ.get("TEST_DATABASE_URL")
    if explicit:
        return explicit
    base = os.environ.get(
        "DATABASE_URL", "postgresql+asyncpg://postgres:password@localhost:5432/ai_interview"
    )
    # Same server, database name + "_test"
    return re.sub(r"/([^/?]+)(\?.*)?$", lambda m: f"/{m.group(1)}_test{m.group(2) or ''}", base)


os.environ["DATABASE_URL"] = _test_database_url()
os.environ["STORAGE_PATH"] = tempfile.mkdtemp(prefix="ai_interview_test_storage_")
os.environ["GEMINI_API_KEY"] = "test-key"
os.environ["GEMINI_MODEL"] = "test-model"
os.environ["JWT_SECRET_KEY"] = "test-jwt-secret"
os.environ["DEBUG"] = "false"
