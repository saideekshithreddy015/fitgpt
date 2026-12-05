from app.security import hash_password, verify_password

def test_password_hash_roundtrip():
    hashed = hash_password("strong-password-123")
    assert hashed != "strong-password-123"
    assert verify_password("strong-password-123", hashed)
    assert not verify_password("wrong-password", hashed)
