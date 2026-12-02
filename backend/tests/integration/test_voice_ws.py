"""
The voice WebSocket used by session.tsx: start_chunk -> audio bytes -> end_chunk -> transcript.
"""
import os
import uuid
from pathlib import Path

from sqlalchemy import func, select

from .conftest import FakeTranscriber

M4A = b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 64


def voice_url(interview_id, token):
    return f"/api/voice/ws/{interview_id}/stream?token={token}"


def test_transcribes_an_answer_without_saving_it(client, active_interview, run_db):
    from app.modules.interviews.model import Answer

    owner = active_interview.owner
    question_id = active_interview.questions[0]["id"]

    with client.websocket_connect(voice_url(active_interview.id, owner.access_token)) as ws:
        assert ws.receive_json()["type"] == "connected"
        ws.send_json({"type": "start_chunk", "question_id": question_id})
        assert ws.receive_json() == {"type": "recording", "question_id": question_id}
        ws.send_bytes(M4A[:40])
        ws.send_bytes(M4A[40:])  # chunks are joined
        ws.send_json({"type": "end_chunk", "question_id": question_id})
        reply = ws.receive_json()

    assert reply == {"type": "transcript", "text": FakeTranscriber.text, "question_id": question_id}
    assert FakeTranscriber.received == [M4A]

    # Audio is kept on disk...
    audio_file = Path(os.environ["STORAGE_PATH"]) / "audio" / active_interview.id / f"{question_id}.webm"
    assert audio_file.read_bytes() == M4A

    # ...but no Answer row: the app submits the transcript over the session WebSocket
    async def count_answers(db):
        return await db.scalar(
            select(func.count()).select_from(Answer).where(Answer.interview_id == uuid.UUID(active_interview.id))
        )

    assert run_db(count_answers) == 0


def test_empty_recording_returns_empty_transcript(client, active_interview):
    question_id = active_interview.questions[0]["id"]
    with client.websocket_connect(voice_url(active_interview.id, active_interview.owner.access_token)) as ws:
        ws.receive_json()
        ws.send_json({"type": "start_chunk", "question_id": question_id})
        ws.receive_json()
        ws.send_json({"type": "end_chunk", "question_id": question_id})
        assert ws.receive_json() == {"type": "transcript", "text": "", "question_id": question_id}
    assert FakeTranscriber.received == []


def test_end_chunk_requires_question_id(client, active_interview):
    with client.websocket_connect(voice_url(active_interview.id, active_interview.owner.access_token)) as ws:
        ws.receive_json()
        ws.send_json({"type": "end_chunk"})
        assert ws.receive_json() == {"type": "error", "message": "question_id required"}


def test_ping_pong(client, active_interview):
    with client.websocket_connect(voice_url(active_interview.id, active_interview.owner.access_token)) as ws:
        ws.receive_json()
        ws.send_json({"type": "ping"})
        assert ws.receive_json() == {"type": "pong"}


def test_refresh_token_is_not_accepted(client, active_interview):
    with client.websocket_connect(voice_url(active_interview.id, active_interview.owner.refresh_token)) as ws:
        assert ws.receive_json() == {"type": "error", "message": "Invalid token type"}
