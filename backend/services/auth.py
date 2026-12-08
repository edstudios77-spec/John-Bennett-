"""Registration, login, token refresh with rotation, logout and password changes."""

import contextlib
from datetime import timedelta

from backend.auth import passwords, tokens
from backend.core.config import Settings
from backend.core.errors import (
    AuthenticationError, ConflictError, PermissionDeniedError, RateLimitedError, ValidationFailedError,
)
from backend.core.ratelimit import RateLimiter
from backend.core.timeutil import utcnow
from backend.domain.models import RefreshSession, Role, User
from backend.repositories.sql import SessionRepository, UserRepository
from backend.services.audit import AuditService

INVALID_CREDENTIALS = "Invalid email or password"


class AuthService:
    def __init__(self, settings: Settings, users: UserRepository, sessions: SessionRepository, audit: AuditService,
                 system_settings, uow=contextlib.nullcontext):
        self.settings = settings
        self.uow = uow  # unit of work: makes token rotation atomic
        self.users = users
        self.sessions = sessions
        self.audit = audit
        self.system_settings = system_settings
        self.login_limiter = RateLimiter(settings.login_rate_limit, settings.login_rate_window_seconds)
        self.register_limiter = RateLimiter(5, 3600)

    # ---------- registration ----------

    def register(self, *, email: str, password: str, display_name: str, ip: str = "") -> User:
        email = email.strip().lower()
        allowed, retry = self.register_limiter.hit(f"register:{ip}")
        if not allowed:
            raise RateLimitedError("Too many registrations from this address", headers={"Retry-After": str(int(retry) + 1)})
        first_user = self.users.count() == 0
        if not first_user and not self.system_settings.get().allow_registration:
            self.audit.record("auth.register", actor_id=None, target=email, outcome="denied", ip=ip, reason="registration closed")
            raise PermissionDeniedError("Registration is closed. Ask an administrator for an account.")
        problems = passwords.password_problems(password, email)
        if problems:
            raise ValidationFailedError("Password does not meet the requirements", details=problems)
        if self.users.get_by_email(email):
            raise ConflictError("A user with this email already exists")
        # The very first account administers the platform.
        user = User(email=email, password_hash=passwords.hash_password(password), display_name=display_name,
                    role=Role.ADMIN if first_user else Role.TRADER)
        self.users.add(user)
        self.audit.record("auth.register", actor_id=user.id, target=user.id, ip=ip, role=user.role.value)
        return user

    # ---------- login / tokens ----------

    def login(self, *, email: str, password: str, ip: str = "", user_agent: str = "") -> tuple[User, dict]:
        email = email.strip().lower()
        key = f"login:{ip}:{email}"
        allowed, retry = self.login_limiter.hit(key)
        if not allowed:
            self.audit.record("auth.login", actor_id=None, target=email, outcome="denied", ip=ip, reason="rate limited")
            raise RateLimitedError("Too many login attempts. Try again later.", headers={"Retry-After": str(int(retry) + 1)})
        user = self.users.get_by_email(email)
        ok = passwords.verify_password(password, user.password_hash if user else None)
        if not user or not ok or not user.is_active:
            self.audit.record("auth.login", actor_id=user.id if user else None, target=email, outcome="failure", ip=ip,
                              reason="inactive" if user and ok else "bad credentials")
            raise AuthenticationError(INVALID_CREDENTIALS)
        self.login_limiter.reset(key)
        if passwords.needs_rehash(user.password_hash):
            user.password_hash = passwords.hash_password(password)
        user.last_login_at = utcnow()
        self.users.update(user)
        pair = self._issue(user, family_id=None, ip=ip, user_agent=user_agent)
        self.audit.record("auth.login", actor_id=user.id, target=user.id, ip=ip)
        return user, pair

    def _issue(self, user: User, *, family_id: str | None, ip: str, user_agent: str) -> dict:
        refresh = tokens.new_refresh_token()
        session = RefreshSession(
            user_id=user.id, token_hash=tokens.hash_token(refresh), family_id=family_id or "",
            expires_at=utcnow() + timedelta(days=self.settings.refresh_token_days), ip=ip, user_agent=user_agent[:200],
        )
        if not family_id:
            session.family_id = session.id
        self.sessions.add(session)
        access, expires = tokens.create_access_token(
            user_id=user.id, role=user.role.value, secret=self.settings.resolved_secret_key(),
            minutes=self.settings.access_token_minutes, session_family=session.family_id,
        )
        return {"access_token": access, "expires_at": expires, "refresh_token": refresh,
                "refresh_expires_at": session.expires_at, "session": session}

    def refresh(self, refresh_token: str, *, ip: str = "", user_agent: str = "") -> tuple[User, dict]:
        """Rotate a refresh token. Runs as one transaction with the session row locked, so two
        concurrent refreshes with the same token cannot both succeed."""
        now = utcnow()
        with self.uow():
            session = self.sessions.get_by_token_hash(tokens.hash_token(refresh_token), for_update=True)
            if session is None:
                outcome = ("invalid", None)
            elif session.revoked_at is not None:
                # A rotated (already used) token was presented again: likely theft. Revoke the whole family.
                outcome = ("reuse", self.sessions.revoke_family(session.family_id, now))
            elif session.expires_at <= now:
                outcome = ("expired", None)
            else:
                user = self.users.get(session.user_id)
                if not user or not user.is_active:
                    self.sessions.revoke_family(session.family_id, now)
                    outcome = ("inactive", None)
                else:
                    pair = self._issue(user, family_id=session.family_id, ip=ip, user_agent=user_agent)
                    session.revoked_at = now
                    session.replaced_by = pair["session"].id
                    self.sessions.update(session)
                    outcome = ("ok", (user, pair))
        # Errors are raised after the transaction commits, so revocations are kept.
        kind, value = outcome
        if kind == "ok":
            return value
        if kind == "reuse":
            self.audit.record("auth.refresh_reuse", actor_id=session.user_id, target=session.family_id, outcome="denied",
                              ip=ip, revoked_sessions=value)
            raise AuthenticationError("Refresh token already used; session revoked. Please log in again.")
        raise AuthenticationError({"invalid": "Invalid refresh token", "expired": "Refresh token expired",
                                   "inactive": "Account is not active"}[kind])

    def logout(self, refresh_token: str, *, actor_id: str) -> None:
        session = self.sessions.get_by_token_hash(tokens.hash_token(refresh_token))
        if session and session.user_id == actor_id:
            self.sessions.revoke_family(session.family_id, utcnow())
        self.audit.record("auth.logout", actor_id=actor_id, target=actor_id)

    def logout_all(self, user_id: str) -> int:
        n = self.sessions.revoke_user(user_id, utcnow())
        self.audit.record("auth.logout_all", actor_id=user_id, target=user_id, revoked_sessions=n)
        return n

    def change_password(self, user_id: str, current: str, new: str) -> None:
        user = self.users.require(user_id)
        if not passwords.verify_password(current, user.password_hash):
            self.audit.record("auth.change_password", actor_id=user_id, target=user_id, outcome="failure")
            raise AuthenticationError("Current password is incorrect")
        problems = passwords.password_problems(new, user.email)
        if current == new:
            problems.append("New password must be different.")
        if problems:
            raise ValidationFailedError("Password does not meet the requirements", details=problems)
        user.password_hash = passwords.hash_password(new)
        self.users.update(user)
        # Sign out every other session.
        self.sessions.revoke_user(user_id, utcnow())
        self.audit.record("auth.change_password", actor_id=user_id, target=user_id)

    # ---------- access tokens ----------

    def authenticate(self, access_token: str) -> tuple[User, dict]:
        try:
            claims = tokens.decode_access_token(access_token, self.settings.resolved_secret_key())
        except tokens.TokenError as e:
            raise AuthenticationError(str(e)) from e
        user = self.users.get(claims["sub"])
        if not user or not user.is_active:
            raise AuthenticationError("Account is not active")
        # Tokens issued before a logout-all / password change are rejected once their session family is revoked.
        family = claims.get("sid")
        if family:
            live = self.sessions.count_live_in_family(family)
            if live == 0:
                raise AuthenticationError("Session has ended")
        return user, claims
