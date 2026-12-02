"""
The full candidate journey over the session WebSocket:
answer every question -> interview COMPLETED -> evaluation -> report + PDF.
"""
import uuid

import pytest
from sqlalchemy import select
from starlette.websockets import WebSocketDisconnect

from .conftest import FakeChatModel, wait_for


def session_url(interview_id, token):
    return f"/api/interviews/ws/{interview_id}/session?token={token}"


def answer_all(client, interview, texts=None):
    """Drive the session WebSocket like the app does; return every server message."""
    owner = interview.owner
    messages = []
    with client.websocket_connect(session_url(interview.id, owner.access_token)) as ws:
        messages.append(ws.receive_json())
        ws.send_json({"type": "hello"})  # the app sends this on open
        for i, q in enumerate(interview.questions):
            text = texts[i] if texts else f"My detailed answer to question {i + 1}."
            ws.send_json({"type": "answer", "question_id": q["id"], "text": text})
            messages.append(ws.receive_json())
    return messages


def wait_for_report(client, interview_id, headers):
    def done():
        res = client.get(f"/api/reports/{interview_id}/summary", headers=headers)
        return res.json() if res.status_code == 200 and res.json()["status"] in ("DONE", "FAILED") else None

    return wait_for(done, timeout=20)


def test_full_session_produces_scored_report_and_pdf(client, active_interview, run_db):
    headers = active_interview.owner.headers
    questions = active_interview.questions
    messages = answer_all(client, active_interview)

    # Server sends the first question, the next one after each answer, then "completed"
    assert messages[0]["type"] == "question"
    assert messages[0]["question_id"] == questions[0]["id"]
    assert [m["question_id"] for m in messages[1:-1]] == [q["id"] for q in questions[1:]]
    assert messages[-1]["type"] == "completed"

    interview = client.get(f"/api/interviews/{active_interview.id}", headers=headers).json()
    assert interview["status"] == "COMPLETED"

    # Exactly one answer per question (no duplicates from the voice path)
    answers = run_db(lambda db: _answers(db, active_interview.id))
    assert sorted(str(a.question_id) for a in answers) == sorted(q["id"] for q in questions)

    # Evaluation runs in the background after the last answer
    report = wait_for_report(client, active_interview.id, headers)
    assert report["status"] == "DONE"
    assert report["overall_score"] == 7.5
    assert report["recommendation"] == "HIRE"
    assert report["integrity_score"] == 10.0  # no cheating events -> 100 / 10
    assert report["report_available"] is True
    assert {a["score"] for a in report["feedback"]["evaluated_answers"]} == {7.0}

    pdf = client.get(f"/api/reports/{active_interview.id}/download", headers=headers)
    assert pdf.status_code == 200
    assert pdf.content.startswith(b"%PDF")


async def _answers(db, interview_id):
    from app.modules.interviews.model import Answer

    result = await db.execute(select(Answer).where(Answer.interview_id == uuid.UUID(interview_id)))
    return result.scalars().all()


def test_low_integrity_forces_reject(client, active_interview):
    headers = active_interview.owner.headers
    for _ in range(4):  # 4 x HIGH = -40 -> integrity 60 (< 70)
        res = client.post(f"/api/cheating/{active_interview.id}/event", headers=headers, json={
            "interview_id": active_interview.id, "category": "TAB_SWITCH", "severity": "HIGH",
        })
        assert res.status_code == 201

    answer_all(client, active_interview)
    report = wait_for_report(client, active_interview.id, headers)

    assert report["recommendation"] == "REJECT"
    assert report["integrity_score"] == 6.0
    assert report["overall_score"] == pytest.approx(7.5 * 0.7)


def test_gemini_failure_uses_rule_based_scoring(client, active_interview):
    FakeChatModel.fail = True
    answer_all(client, active_interview)
    report = wait_for_report(client, active_interview.id, active_interview.owner.headers)

    assert report["status"] == "DONE"
    assert report["recommendation"] == "MAYBE"
    assert "manual review" in report["feedback"]["narrative"].lower()


def test_invalid_token_is_rejected(client, active_interview):
    with client.websocket_connect(session_url(active_interview.id, "not-a-token")) as ws:
        assert ws.receive_json() == {"type": "error", "message": "Authentication failed"}
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    assert exc.value.code == 4001


def test_report_endpoints_before_completion(client, active_interview, register):
    headers = active_interview.owner.headers
    assert client.get(f"/api/reports/{active_interview.id}/summary", headers=headers).status_code == 404
    assert client.get(f"/api/reports/{active_interview.id}/download", headers=headers).status_code == 404

    stranger = register("CANDIDATE")
    assert client.get(f"/api/reports/{active_interview.id}/summary", headers=stranger.headers).status_code == 403
