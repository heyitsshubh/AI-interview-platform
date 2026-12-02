import asyncio
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.modules.cheating.model import CheatingCategory, SeverityLevel
from app.modules.cheating.service import CheatingService

INTERVIEW_ID = uuid.uuid4()


def event(category: CheatingCategory, severity: SeverityLevel):
    return SimpleNamespace(
        id=uuid.uuid4(),
        interview_id=INTERVIEW_ID,
        user_id=uuid.uuid4(),
        category=category,
        severity=severity,
        description=None,
        metadata_json=None,
        created_at=datetime.now(timezone.utc),
    )


def report_for(monkeypatch, events):
    service = CheatingService()

    async def fake_get_events(db, interview_id):
        return events

    monkeypatch.setattr(service, "get_events", fake_get_events)
    return asyncio.run(service.get_cheating_report(db=None, interview_id=INTERVIEW_ID))


def test_no_events_means_full_integrity(monkeypatch):
    report = report_for(monkeypatch, [])
    assert report.total_events == 0
    assert report.integrity_score == 100.0
    assert report.risk_level == "LOW"


def test_penalties_per_severity(monkeypatch):
    events = [
        event(CheatingCategory.WINDOW_BLUR, SeverityLevel.LOW),       # -2
        event(CheatingCategory.TAB_SWITCH, SeverityLevel.MEDIUM),     # -5
        event(CheatingCategory.MULTIPLE_FACES, SeverityLevel.HIGH),   # -10
    ]
    report = report_for(monkeypatch, events)
    assert report.total_events == 3
    assert report.integrity_score == 83.0
    assert len(report.events) == 3


@pytest.mark.parametrize(
    "high_events, score, risk",
    [
        (1, 90.0, "LOW"),       # boundary: >= 90
        (2, 80.0, "MEDIUM"),
        (3, 70.0, "MEDIUM"),    # boundary: >= 70
        (4, 60.0, "HIGH"),
        (5, 50.0, "HIGH"),      # boundary: >= 50
        (6, 40.0, "CRITICAL"),
        (12, 0.0, "CRITICAL"),  # never below zero
    ],
)
def test_risk_levels(monkeypatch, high_events, score, risk):
    events = [event(CheatingCategory.TAB_SWITCH, SeverityLevel.HIGH)] * high_events
    report = report_for(monkeypatch, events)
    assert report.integrity_score == score
    assert report.risk_level == risk


@pytest.mark.xfail(
    strict=True,
    reason="Known bug: str() of a str-Enum on Python 3.12 gives 'CheatingCategory.TAB_SWITCH', "
    "so the recruiter's 'By Category' table shows the wrong labels. Use .value in the service.",
)
def test_breakdown_keys_are_plain_category_and_severity_names(monkeypatch):
    report = report_for(monkeypatch, [event(CheatingCategory.TAB_SWITCH, SeverityLevel.MEDIUM)])
    assert report.by_category == {"TAB_SWITCH": 1}
    assert report.by_severity == {"MEDIUM": 1}
