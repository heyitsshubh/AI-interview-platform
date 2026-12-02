import pytest
from pydantic import ValidationError

from app.modules.auth.schema import SignupRequest

VALID = {"email": "a@example.com", "password": "Secret123", "full_name": "Ada Lovelace"}


def test_valid_signup_defaults_to_candidate():
    req = SignupRequest(**VALID)
    assert req.role == "CANDIDATE"


@pytest.mark.parametrize(
    "password, message",
    [
        ("secret123", "uppercase"),
        ("SecretPass", "digit"),
        ("Sec1", "at least 8"),
    ],
)
def test_weak_passwords_are_rejected(password, message):
    with pytest.raises(ValidationError) as exc:
        SignupRequest(**{**VALID, "password": password})
    assert message in str(exc.value)


@pytest.mark.parametrize(
    "field, value",
    [
        ("email", "not-an-email"),
        ("full_name", "A"),
        ("role", "ADMIN"),
    ],
)
def test_invalid_fields_are_rejected(field, value):
    with pytest.raises(ValidationError):
        SignupRequest(**{**VALID, field: value})


def test_recruiter_role_is_allowed():
    assert SignupRequest(**{**VALID, "role": "RECRUITER"}).role == "RECRUITER"
