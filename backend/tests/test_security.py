from app.core.security import create_access_token, decode_token, hash_password, verify_password


def test_password_hash_roundtrip():
    h = hash_password("s3cret-pass")
    assert h != "s3cret-pass" and verify_password("s3cret-pass", h)
    assert not verify_password("wrong", h)


def test_jwt_roundtrip():
    claims = decode_token(create_access_token("user-1", "registered"))
    assert claims["sub"] == "user-1" and claims["role"] == "registered"
