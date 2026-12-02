"""
Integration fixtures: the real FastAPI app (HTTP + WebSockets) against a real
PostgreSQL test database. External services are replaced with fakes:

- Gemini chat (question generation, scoring) -> FakeChatModel
- Celery queue -> runs the question-generation coroutine in-process
- Gemini voice transcription -> FakeTranscriber
"""
import asyncio
import io
import json
import os
import re
import time
import uuid
from types import SimpleNamespace

import pytest


def pytest_collection_modifyitems(config, items):
    """Tag everything in this folder, so `pytest -m "not integration"` runs only unit tests."""
    for item in items:
        if f"{os.sep}integration{os.sep}" in str(item.fspath):
            item.add_marker(pytest.mark.integration)


# ── Database ────────────────────────────────────────────────────────────────

def _reset_test_database() -> None:
    """Create the *_test database if needed and wipe its schema."""
    import asyncpg
    from sqlalchemy.engine import make_url

    url = make_url(os.environ["DATABASE_URL"])
    if not url.database.endswith("_test"):
        raise RuntimeError(f"Refusing to wipe non-test database {url.database!r}")

    conn_args = dict(user=url.username, password=url.password, host=url.host, port=url.port or 5432)

    async def run():
        admin = await asyncpg.connect(database="postgres", **conn_args)
        try:
            exists = await admin.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database)
            if not exists:
                await admin.execute(f'CREATE DATABASE "{url.database}"')
        finally:
            await admin.close()
        db = await asyncpg.connect(database=url.database, **conn_args)
        try:
            await db.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        finally:
            await db.close()

    asyncio.run(run())


# ── Fakes ───────────────────────────────────────────────────────────────────

class FakeChatModel:
    """Stands in for langchain_google_genai.ChatGoogleGenerativeAI."""

    fail = False
    created: list[dict] = []
    prompts: list[str] = []

    def __init__(self, **kwargs):
        FakeChatModel.created.append(kwargs)

    async def ainvoke(self, messages):
        prompt = messages[-1].content
        FakeChatModel.prompts.append(prompt)
        if FakeChatModel.fail:
            raise RuntimeError("Gemini unavailable (fake)")

        if "interview questions" in prompt:
            count = int(re.search(r"Generate exactly (\d+)", prompt).group(1))
            questions = [
                {"text": f"Fake question {i + 1}?", "type": "TECHNICAL"} for i in range(count)
            ]
            # Wrapped in a markdown fence, as Gemini often does
            return SimpleNamespace(content="```json\n" + json.dumps(questions) + "\n```")

        if "Evaluate this interview" in prompt:
            answer_ids = re.findall(r"Answer ID: ([0-9a-f-]{36})", prompt)
            return SimpleNamespace(content=json.dumps({
                "recommendation": "HIRE",
                "feedback_narrative": "Solid answers (fake evaluation).",
                "scores": {"overall_score": 7.5, "technical_score": 7.0, "communication_score": 8.0},
                "evaluated_answers": [
                    {"answer_id": a, "score": 7.0, "feedback": "Good."} for a in answer_ids
                ],
            }))

        raise AssertionError(f"Unexpected prompt sent to Gemini: {prompt[:120]}")


class FakeTranscriber:
    text = "I have five years of Python experience."
    received: list[bytes] = []

    @classmethod
    async def transcribe(cls, audio_bytes: bytes, sample_rate: int = 16000) -> str:
        cls.received.append(audio_bytes)
        return cls.text


@pytest.fixture(autouse=True)
def _reset_fakes():
    FakeChatModel.fail = False
    FakeChatModel.created.clear()
    FakeChatModel.prompts.clear()
    FakeTranscriber.text = "I have five years of Python experience."
    FakeTranscriber.received.clear()
    yield


# ── App client ──────────────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def client():
    _reset_test_database()

    import langchain_google_genai
    from fastapi.testclient import TestClient

    from app.main import app
    from app.modules.voice import service as voice_service
    from app.tasks import celery_tasks

    background = set()

    def fake_delay(interview_id: str):
        # Called from inside the async route: run the real task body on the app's loop
        task = asyncio.get_running_loop().create_task(
            celery_tasks._generate_interview_questions_async(interview_id)
        )
        background.add(task)
        task.add_done_callback(background.discard)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(langchain_google_genai, "ChatGoogleGenerativeAI", FakeChatModel)
        mp.setattr(celery_tasks.generate_questions_task, "delay", fake_delay)
        mp.setattr(voice_service._processor, "transcribe_audio_chunk", FakeTranscriber.transcribe)
        with TestClient(app) as test_client:  # runs startup: create tables, seed roles
            yield test_client


# ── Helpers ─────────────────────────────────────────────────────────────────

def wait_for(check, timeout=10.0, interval=0.1):
    """Poll `check()` until it returns something truthy."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        result = check()
        if result:
            return result
        time.sleep(interval)
    raise AssertionError(f"Condition not met within {timeout}s")


def make_pdf(text: str = "Backend engineer. Skills: Python, FastAPI, PostgreSQL.") -> bytes:
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    pdf.drawString(72, 750, text)
    pdf.save()
    return buf.getvalue()


@pytest.fixture
def run_db(client):
    """Run `async fn(session)` on the app's event loop and return its result."""
    from app.core.database import AsyncSessionLocal

    def run(fn):
        async def wrapper():
            async with AsyncSessionLocal() as session:
                return await fn(session)

        return client.portal.call(wrapper)

    return run


@pytest.fixture
def register(client):
    """Sign up a new user and return a SimpleNamespace with id, headers and tokens."""

    def _register(role="CANDIDATE"):
        email = f"{role.lower()}_{uuid.uuid4().hex[:10]}@example.com"
        res = client.post("/api/auth/signup", json={
            "email": email, "password": "Secret123", "full_name": f"Test {role.title()}", "role": role,
        })
        assert res.status_code == 201, res.text
        tokens = res.json()
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}
        me = client.get("/api/auth/me", headers=headers).json()
        return SimpleNamespace(
            id=me["id"], email=email, password="Secret123", headers=headers,
            access_token=tokens["access_token"], refresh_token=tokens["refresh_token"],
        )

    return _register


@pytest.fixture
def candidate(register):
    return register("CANDIDATE")


@pytest.fixture
def recruiter(register):
    return register("RECRUITER")


@pytest.fixture
def create_interview(client):
    """Create an interview and wait for its (fake) questions to be generated."""

    def _create(user, total_questions=3, resume_id=None, wait=True):
        body = {"job_title": "Backend Engineer", "total_questions": total_questions}
        if resume_id:
            body["resume_id"] = resume_id
        res = client.post("/api/interviews/", headers=user.headers, json=body)
        assert res.status_code == 201, res.text
        interview = res.json()
        if wait:
            # The task saves questions one by one and sets ACTIVE once they are all stored
            wait_for(lambda: client.get(
                f"/api/interviews/{interview['id']}", headers=user.headers).json()["status"] == "ACTIVE")
        return interview

    return _create


@pytest.fixture
def active_interview(client, candidate, create_interview):
    """An ACTIVE interview with questions, owned by `candidate`."""
    interview = create_interview(candidate)
    res = client.post(f"/api/interviews/{interview['id']}/start", headers=candidate.headers)
    assert res.json()["status"] == "ACTIVE", res.text
    questions = client.get(f"/api/interviews/{interview['id']}/questions", headers=candidate.headers).json()
    return SimpleNamespace(id=interview["id"], questions=questions, owner=candidate)
