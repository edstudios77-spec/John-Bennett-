from fastapi import APIRouter, Depends, Request, Response, status

from backend.api.deps import client_ip, current_user, get_services
from backend.domain.models import User
from backend.schemas.auth import (
    ChangePasswordRequest, LoginRequest, RefreshRequest, RegisterRequest, TokenPair, UserOut,
)
from backend.schemas.common import ERRORS_AUTH, ERRORS_VALIDATION, ErrorResponse, Message
from backend.services.container import Services

router = APIRouter(prefix="/auth", tags=["auth"])


def _pair(user: User, pair: dict) -> TokenPair:
    return TokenPair(access_token=pair["access_token"], expires_at=pair["expires_at"], refresh_token=pair["refresh_token"],
                     refresh_expires_at=pair["refresh_expires_at"], user=UserOut.model_validate(user))



@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED,
             summary="Create an account (the first account becomes admin)",
             responses={403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, **ERRORS_VALIDATION})
def register(body: RegisterRequest, request: Request, services: Services = Depends(get_services)):
    return services.auth.register(email=body.email, password=body.password, display_name=body.display_name, ip=client_ip(request))


@router.post("/login", response_model=TokenPair, summary="Log in with email and password",
             responses={401: {"model": ErrorResponse}, 429: {"model": ErrorResponse}, **ERRORS_VALIDATION})
def login(body: LoginRequest, request: Request, services: Services = Depends(get_services)):
    user, pair = services.auth.login(email=body.email, password=body.password, ip=client_ip(request),
                                     user_agent=request.headers.get("user-agent", ""))
    return _pair(user, pair)


@router.post("/refresh", response_model=TokenPair, summary="Exchange a refresh token for new tokens (rotation)",
             responses={401: {"model": ErrorResponse}})
def refresh(body: RefreshRequest, request: Request, services: Services = Depends(get_services)):
    user, pair = services.auth.refresh(body.refresh_token, ip=client_ip(request), user_agent=request.headers.get("user-agent", ""))
    return _pair(user, pair)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="End this session", responses=ERRORS_AUTH)
def logout(body: RefreshRequest, user: User = Depends(current_user), services: Services = Depends(get_services)):
    services.auth.logout(body.refresh_token, actor_id=user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout-all", response_model=Message, summary="End every session of this account", responses=ERRORS_AUTH)
def logout_all(user: User = Depends(current_user), services: Services = Depends(get_services)):
    n = services.auth.logout_all(user.id)
    return Message(message=f"Ended {n} session(s)")


@router.get("/me", response_model=UserOut, summary="The current user", responses=ERRORS_AUTH)
def me(user: User = Depends(current_user)):
    return user


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT,
             summary="Change password (ends all sessions)", responses={**ERRORS_AUTH, **ERRORS_VALIDATION})
def change_password(body: ChangePasswordRequest, user: User = Depends(current_user), services: Services = Depends(get_services)):
    services.auth.change_password(user.id, body.current_password, body.new_password)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
