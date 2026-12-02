from app.core.security import hash_password, verify_password


def test_hash_is_not_plain_text_and_verifies():
    hashed = hash_password("Secret123")
    assert hashed != "Secret123"
    assert hashed.startswith("$2")  # bcrypt
    assert verify_password("Secret123", hashed)


def test_wrong_password_does_not_verify():
    assert not verify_password("Secret124", hash_password("Secret123"))


def test_same_password_gets_different_salted_hashes():
    assert hash_password("Secret123") != hash_password("Secret123")
