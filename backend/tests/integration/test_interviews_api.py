import uuid

import pytest

from .conftest import FakeChatModel, make_pdf


def get_questions(client, user, interview_id):
    return client.get(f"/api/interviews/{interview_id}/questions", headers=user.headers).json()


def test_create_generates_questions_with_configured_model(client, candidate, create_interview):
    interview = create_interview(candidate, total_questions=4)
    assert interview["status"] == "PENDING"

    questions = get_questions(client, candidate, interview["id"])
    assert [q["text"] for q in questions] == [f"Fake question {i}?" for i in range(1, 5)]
    assert [q["order_index"] for q in questions] == [1, 2, 3, 4]
    # Fix 4: every Gemini call uses the single GEMINI_MODEL setting
    assert FakeChatModel.created[0]["model"] == "test-model"


def test_question_prompt_includes_resume_text(client, candidate, create_interview):
    upload = client.post(
        "/api/resumes/upload", headers=candidate.headers,
        files={"file": ("cv.pdf", make_pdf("Built a Kafka pipeline at Acme"), "application/pdf")},
    )
    create_interview(candidate, resume_id=upload.json()["id"])
    assert "Kafka pipeline at Acme" in FakeChatModel.prompts[0]


def test_gemini_failure_falls_back_to_builtin_questions(client, candidate, create_interview):
    FakeChatModel.fail = True
    interview = create_interview(candidate, total_questions=3)

    questions = get_questions(client, candidate, interview["id"])
    assert len(questions) == 3
    assert questions[0]["text"] == "Tell me about your background and experience as a Backend Engineer."


def test_start_makes_interview_active(client, candidate, create_interview):
    interview = create_interview(candidate)
    res = client.post(f"/api/interviews/{interview['id']}/start", headers=candidate.headers)
    assert res.status_code == 200
    assert res.json()["status"] == "ACTIVE"
    assert client.get(f"/api/interviews/{interview['id']}", headers=candidate.headers).json()["status"] == "ACTIVE"


def test_complete_is_idempotent(client, active_interview):
    url = f"/api/interviews/{active_interview.id}/complete"
    headers = active_interview.owner.headers
    assert client.post(url, headers=headers).json() == {"status": "COMPLETED"}
    # The app calls this again after the WebSocket already completed the interview
    second = client.post(url, headers=headers)
    assert second.status_code == 200
    assert second.json() == {"status": "COMPLETED"}


def test_history_only_shows_own_interviews(client, candidate, register, create_interview):
    mine = create_interview(candidate, wait=False)
    other = register("CANDIDATE")
    theirs = create_interview(other, wait=False)

    ids = [i["id"] for i in client.get("/api/interviews/history", headers=candidate.headers).json()]
    assert mine["id"] in ids
    assert theirs["id"] not in ids


def test_other_candidate_cannot_open_my_interview(client, candidate, register, create_interview):
    interview = create_interview(candidate, wait=False)
    other = register("CANDIDATE")
    assert client.get(f"/api/interviews/{interview['id']}", headers=other.headers).status_code == 403


def test_unknown_interview_is_404(client, candidate):
    assert client.get(f"/api/interviews/{uuid.uuid4()}", headers=candidate.headers).status_code == 404


def test_recruiter_cannot_create_interview(client, recruiter):
    res = client.post("/api/interviews/", headers=recruiter.headers, json={"job_title": "X"})
    assert res.status_code == 403


def test_delete_interview(client, candidate, create_interview):
    interview = create_interview(candidate)
    assert client.delete(f"/api/interviews/{interview['id']}", headers=candidate.headers).status_code == 204
    assert client.get(f"/api/interviews/{interview['id']}", headers=candidate.headers).status_code == 404


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: if question generation runs again for an interview that already has "
    "questions, celery_tasks sets it back to ACTIVE, even when it is COMPLETED.",
)
def test_rerunning_question_generation_keeps_completed_interview_completed(client, active_interview):
    from app.tasks.celery_tasks import _generate_interview_questions_async

    client.post(f"/api/interviews/{active_interview.id}/complete", headers=active_interview.owner.headers)
    client.portal.call(_generate_interview_questions_async, active_interview.id)

    status = client.get(f"/api/interviews/{active_interview.id}", headers=active_interview.owner.headers)
    assert status.json()["status"] == "COMPLETED"
