"""Stored MT5 accounts. Credentials go in, never come out."""

from fastapi import APIRouter, Depends, Query, Request, status

from backend.api.deps import client_ip, current_user, get_services, require_trader
from backend.domain.models import User
from backend.schemas.common import ERRORS_AUTH, ERRORS_NOT_FOUND, ERRORS_VALIDATION, ErrorResponse
from backend.schemas.misc import ConnectionLogOut, MT5AccountCreate, MT5AccountOut, MT5AccountUpdate
from backend.services.container import Services

router = APIRouter(prefix="/mt5/accounts", tags=["mt5"])
WRITE = {**ERRORS_AUTH, **ERRORS_VALIDATION, 409: {"model": ErrorResponse}}


@router.get("", response_model=list[MT5AccountOut], summary="Your stored MT5 accounts (passwords are never returned)", responses=ERRORS_AUTH)
def list_accounts(user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.mt5_accounts.list(user)


@router.post("", response_model=MT5AccountOut, status_code=status.HTTP_201_CREATED,
             summary="Store an MT5 account; the password is encrypted at rest", responses=WRITE)
def create_account(body: MT5AccountCreate, request: Request, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.mt5_accounts.create(user, body, ip=client_ip(request))


@router.get("/{account_id}", response_model=MT5AccountOut, summary="One stored MT5 account", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def get_account(account_id: str, user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.mt5_accounts.get(user, account_id)


@router.patch("/{account_id}", response_model=MT5AccountOut, summary="Change label, server, terminal path or password",
              responses={**WRITE, **ERRORS_NOT_FOUND})
def update_account(account_id: str, body: MT5AccountUpdate, request: Request, user: User = Depends(require_trader),
                   services: Services = Depends(get_services)):
    return services.mt5_accounts.update(user, account_id, body, ip=client_ip(request))


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a stored MT5 account and its encrypted password",
               responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def delete_account(account_id: str, request: Request, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    services.mt5_accounts.delete(user, account_id, ip=client_ip(request))


@router.get("/{account_id}/connection-logs", response_model=list[ConnectionLogOut], summary="Connection history (filled from Phase 5)",
            responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def connection_logs(account_id: str, limit: int = Query(50, ge=1, le=200), user: User = Depends(current_user),
                    services: Services = Depends(get_services)):
    return services.mt5_accounts.connection_logs(user, account_id, limit)
