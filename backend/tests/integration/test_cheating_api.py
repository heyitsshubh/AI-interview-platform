import uuid

import pytest


def report_event(client, user, interview_id, category="TAB_SWITCH", severity="MEDIUM"):
    return client.post(f"/api/cheating/{interview_id}/event", headers=user.headers, json={
        "interview_id": str(interview_id), "category": category, "severity": severity,
        "description": "User left app during interview",
    })


def test_candidate_event_lowers_integrity(client, active_interview, recruiter):
    res = report_event(client, active_interview.owner, active_interview.id)
    assert res.status_code == 201
    assert res.json()["category"] == "TAB_SWITCH"

    report = client.get(f"/api/cheating/{active_interview.id}/report", headers=recruiter.headers)
    assert report.status_code == 200
    assert report.json()["total_events"] == 1
    assert report.json()["integrity_score"] == 95.0
    assert report.json()["risk_level"] == "LOW"

    events = client.get(f"/api/cheating/{active_interview.id}/events", headers=recruiter.headers).json()
    assert [e["severity"] for e in events] == ["MEDIUM"]


def test_only_recruiters_can_read_cheating_data(client, active_interview):
    owner = active_interview.owner
    assert client.get(f"/api/cheating/{active_interview.id}/report", headers=owner.headers).status_code == 403
    assert client.get(f"/api/cheating/{active_interview.id}/events", headers=owner.headers).status_code == 403


def test_only_candidates_can_report_events(client, active_interview, recruiter):
    assert report_event(client, recruiter, active_interview.id).status_code == 403


def test_unknown_category_is_rejected(client, active_interview):
    assert report_event(client, active_interview.owner, active_interview.id, category="TELEPATHY").status_code == 422


@pytest.mark.xfail(
    strict=True,
    reason="Known security bug: any candidate can file cheating events on another "
    "candidate's interview and push their integrity below 70 (forced REJECT).",
)
def test_cannot_report_events_on_someone_elses_interview(client, active_interview, register):
    attacker = register("CANDIDATE")
    res = report_event(client, attacker, active_interview.id, category="MULTIPLE_FACES", severity="HIGH")
    assert res.status_code in (403, 404)


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: an unknown interview id hits a foreign-key error (500) instead of 404.",
)
def test_unknown_interview_returns_404(client, candidate):
    assert report_event(client, candidate, uuid.uuid4()).status_code == 404
