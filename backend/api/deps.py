"""FastAPI dependencies: the service container, the current user and role checks."""

from collections.abc import Callable

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.core.errors import AuthenticationError, PermissionDeniedError
from backend.domain.models import Role, User
from backend.services.container import Services

bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login or /auth/refresh")


def get_services(request: Request) -> Services:
    return request.app.state.services


def client_ip(request: Request) -> str:
    # Behind a reverse proxy, configure uvicorn --proxy-headers --forwarded-allow-ips (Phase 12).
    return request.client.host if request.client else ""


def current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    services: Services = Depends(get_services),
) -> User:
    if creds is None or creds.scheme.lower() != "bearer" or not creds.credentials:
        raise AuthenticationError("Authentication required")
    user, claims = services.auth.authenticate(creds.credentials)
    request.state.user = user
    request.state.token_claims = claims
    return user


def require_roles(*roles: Role) -> Callable[..., User]:
    allowed = {r.value if isinstance(r, Role) else r for r in roles}

    def checker(user: User = Depends(current_user)) -> User:
        if user.role.value not in allowed:
            raise PermissionDeniedError("Your role does not permit this action")
        return user

    return checker


# Common role sets
require_admin = require_roles(Role.ADMIN)
require_trader = require_roles(Role.ADMIN, Role.TRADER)  # can change trading configuration
