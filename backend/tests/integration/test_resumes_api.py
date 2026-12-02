from .conftest import make_pdf, wait_for


def upload(client, user, content=None, filename="resume.pdf", content_type="application/pdf"):
    return client.post(
        "/api/resumes/upload",
        headers=user.headers,
        files={"file": (filename, content if content is not None else make_pdf(), content_type)},
    )


def test_upload_extracts_text(client, candidate):
    res = upload(client, candidate, make_pdf("Skills: Python, FastAPI, PostgreSQL"))
    assert res.status_code == 201, res.text
    resume_id = res.json()["id"]

    def finished():
        resume = client.get(f"/api/resumes/{resume_id}", headers=candidate.headers).json()
        return resume if resume["status"] in ("DONE", "FAILED") else None

    resume = wait_for(finished)
    assert resume["status"] == "DONE"
    assert "FastAPI" in resume["extracted_text"]


def test_non_pdf_is_rejected(client, candidate):
    res = upload(client, candidate, b"hello", filename="notes.txt", content_type="text/plain")
    assert res.status_code == 422


def test_list_my_resumes(client, candidate):
    resume_id = upload(client, candidate).json()["id"]
    res = client.get("/api/resumes/me", headers=candidate.headers)
    assert res.status_code == 200
    assert resume_id in [r["id"] for r in res.json()]


def test_other_candidate_cannot_read_my_resume(client, candidate, register):
    resume_id = upload(client, candidate).json()["id"]
    other = register("CANDIDATE")
    assert client.get(f"/api/resumes/{resume_id}", headers=other.headers).status_code == 403


def test_recruiter_cannot_upload(client, recruiter):
    assert upload(client, recruiter).status_code == 403


def test_delete_resume(client, candidate):
    resume_id = upload(client, candidate).json()["id"]
    assert client.delete(f"/api/resumes/{resume_id}", headers=candidate.headers).status_code == 204
    assert client.get(f"/api/resumes/{resume_id}", headers=candidate.headers).status_code == 404
