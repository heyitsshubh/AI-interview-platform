from datetime import timedelta

import pytest
from fastapi import HTTPException

from app.core.jwt import (
    _create_token,
    create_access_token,
    create_refresh_token,
    decode_token,
    extract_roles,
    extract_user_id,
)


def test_access_token_round_trip():
    payload = decode_token(create_access_token("user-1", ["CANDIDATE"]))
    assert payload["sub"] == "user-1"
    assert payload["roles"] == ["CANDIDATE"]
    assert payload["type"] == "access"
    assert payload["exp"] > payload["iat"]


def test_refresh_token_has_refresh_type_and_no_roles():
    payload = decode_token(create_refresh_token("user-1"))
    assert payload["type"] == "refresh"
    assert "roles" not in payload


def test_extract_helpers():
    token = create_access_token("user-9", ["RECRUITER"])
    assert extract_user_id(token) == "user-9"
    assert extract_roles(token) == ["RECRUITER"]


def test_tampered_token_is_rejected():
    token = create_access_token("user-1", ["CANDIDATE"])
    tampered = token[:-2] + ("aa" if not token.endswith("aa") else "bb")
    with pytest.raises(HTTPException) as exc:
        decode_token(tampered)
    assert exc.value.status_code == 401


def test_expired_token_is_rejected():
    token = _create_token({"sub": "user-1", "type": "access"}, timedelta(seconds=-1))
    with pytest.raises(HTTPException) as exc:
        decode_token(token)
    assert exc.value.status_code == 401


def test_token_without_subject_is_rejected():
    token = _create_token({"type": "access"}, timedelta(minutes=5))
    with pytest.raises(HTTPException) as exc:
        decode_token(token)
    assert exc.value.status_code == 401
