"""JWT access tokens and opaque refresh tokens."""

import hashlib
import secrets
from datetime import datetime, timedelta

import jwt

from backend.core.timeutil import utcnow

ALGORITHM = "HS256"
ISSUER = "ai-mt5-platform"
AUDIENCE = "ai-mt5-platform-api"


class TokenError(Exception):
    pass


def create_access_token(*, user_id: str, role: str, secret: str, minutes: int, session_family: str | None = None) -> tuple[str, datetime]:
    now = utcnow()
    expires = now + timedelta(minutes=minutes)
    claims = {
        "sub": user_id, "role": role, "type": "access",
        "iat": now, "nbf": now, "exp": expires,
        "iss": ISSUER, "aud": AUDIENCE, "jti": secrets.token_hex(8),
    }
    if session_family:
        claims["sid"] = session_family
    return jwt.encode(claims, secret, algorithm=ALGORITHM), expires


def decode_access_token(token: str, secret: str) -> dict:
    try:
        claims = jwt.decode(
            token, secret, algorithms=[ALGORITHM], audience=AUDIENCE, issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "type"]},
        )
    except jwt.ExpiredSignatureError as e:
        raise TokenError("Access token expired") from e
    except jwt.PyJWTError as e:
        raise TokenError("Invalid access token") from e
    if claims.get("type") != "access":
        raise TokenError("Wrong token type")
    return claims


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
