def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


def test_signup_returns_tokens_and_assigns_role(client, register):
    user = register("CANDIDATE")
    me = client.get("/api/auth/me", headers=user.headers)
    assert me.status_code == 200
    assert me.json()["email"] == user.email
    assert me.json()["roles"] == ["CANDIDATE"]


def test_duplicate_email_is_rejected(client, candidate):
    res = client.post("/api/auth/signup", json={
        "email": candidate.email, "password": "Secret123", "full_name": "Copy Cat",
    })
    assert res.status_code == 409


def test_weak_password_is_rejected(client):
    res = client.post("/api/auth/signup", json={
        "email": "weak@example.com", "password": "weakpass", "full_name": "Weak",
    })
    assert res.status_code == 422


def test_login_success_and_failures(client, candidate):
    ok = client.post("/api/auth/login", json={"email": candidate.email, "password": candidate.password})
    assert ok.status_code == 200
    assert {"access_token", "refresh_token"} <= ok.json().keys()

    wrong_pw = client.post("/api/auth/login", json={"email": candidate.email, "password": "Wrong1234"})
    assert wrong_pw.status_code == 401

    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "Secret123"})
    assert unknown.status_code == 401


def test_refresh_token_flow(client, candidate):
    res = client.post("/api/auth/refresh", json={"refresh_token": candidate.refresh_token})
    assert res.status_code == 200
    new_access = res.json()["access_token"]
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 200


def test_access_token_cannot_be_used_to_refresh(client, candidate):
    res = client.post("/api/auth/refresh", json={"refresh_token": candidate.access_token})
    assert res.status_code == 401


def test_refresh_token_cannot_be_used_as_access_token(client, candidate):
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {candidate.refresh_token}"})
    assert res.status_code == 401


def test_protected_routes_need_a_valid_token(client):
    assert client.get("/api/auth/me").status_code == 403
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_logout(client, candidate):
    assert client.post("/api/auth/logout", headers=candidate.headers).status_code == 200


def test_update_profile(client, candidate):
    res = client.patch("/api/users/me", headers=candidate.headers, json={"full_name": "Renamed Person"})
    assert res.status_code == 200
    assert res.json()["full_name"] == "Renamed Person"


def test_only_recruiters_can_list_candidates(client, candidate, recruiter):
    res = client.get("/api/users", headers=recruiter.headers)
    assert res.status_code == 200
    assert candidate.email in [u["email"] for u in res.json()]

    assert client.get("/api/users", headers=candidate.headers).status_code == 403
