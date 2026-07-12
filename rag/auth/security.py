from datetime import datetime, timedelta, timezone

import bcrypt
import jwt


def _to_bytes(plain: str) -> bytes:
    # bcrypt only uses the first 72 bytes; truncate explicitly (passlib did the
    # same) so bcrypt>=5 doesn't raise on longer passwords
    return plain.encode("utf-8")[:72]


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(_to_bytes(plain), bcrypt.gensalt(rounds=12)).decode("ascii")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(_to_bytes(plain), hashed.encode("ascii"))
    except ValueError:  # malformed stored hash
        return False


def create_access_token(subject: str, secret: str, expires_minutes: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def decode_access_token(token: str, secret: str) -> dict:
    # raises jwt.ExpiredSignatureError (subclass of InvalidTokenError) on expiry,
    # jwt.InvalidTokenError on bad signature / malformed token.
    return jwt.decode(token, secret, algorithms=["HS256"])
