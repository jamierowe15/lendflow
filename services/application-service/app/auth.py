"""Authentication (who are you?) and authorization (what may you do?).

Passwords are stored as salted PBKDF2-SHA256 hashes and compared in constant
time. Access tokens are short-lived HS256 JWTs carrying the user's role.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import Enum

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

PBKDF2_ITERATIONS = 200_000


class Role(str, Enum):
    APPLICANT = "applicant"
    UNDERWRITER = "underwriter"


@dataclass(frozen=True)
class User:
    username: str
    role: Role


def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"{salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt_hex, digest_hex = stored.split("$")
    candidate = hash_password(password, bytes.fromhex(salt_hex)).split("$")[1]
    return hmac.compare_digest(candidate, digest_hex)


# Demo users. In production this would be an identity provider (e.g. Azure AD
# / Entra ID via OIDC) rather than a local table.
_USERS: dict[str, tuple[str, Role]] = {
    "alice": (hash_password("alice-pass"), Role.APPLICANT),
    "bob": (hash_password("bob-pass"), Role.APPLICANT),
    "uma": (hash_password("uma-pass"), Role.UNDERWRITER),
}


def authenticate(username: str, password: str) -> User | None:
    record = _USERS.get(username)
    if record is None:
        # Still burn the hashing time so response timing doesn't reveal
        # whether the username exists.
        verify_password(password, hash_password("dummy"))
        return None
    stored, role = record
    return User(username, role) if verify_password(password, stored) else None


def issue_token(user: User, secret: str, ttl_minutes: int) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": user.username,
        "role": user.role.value,
        "iat": now,
        "exp": now + timedelta(minutes=ttl_minutes),
        "iss": "lendflow-application-service",
    }
    return jwt.encode(claims, secret, algorithm="HS256")


_bearer = HTTPBearer(auto_error=False)


def current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail="invalid or missing access token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise unauthorized
    try:
        claims = jwt.decode(
            creds.credentials,
            request.app.state.settings.jwt_secret,
            algorithms=["HS256"],  # pin the algorithm; never trust the token header
            issuer="lendflow-application-service",
            options={"require": ["exp", "sub", "role"]},
        )
        return User(claims["sub"], Role(claims["role"]))
    except (jwt.PyJWTError, ValueError):
        raise unauthorized from None


def require_role(role: Role):
    def checker(user: User = Depends(current_user)) -> User:
        if user.role is not role:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"requires role '{role.value}'")
        return user

    return checker
