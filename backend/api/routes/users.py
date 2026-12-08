from fastapi import APIRouter, Depends, Query

from backend.api.deps import current_user, get_services, require_admin
from backend.domain.models import User
from backend.schemas.auth import UserOut, UserUpdate
from backend.schemas.common import ERRORS_AUTH, ERRORS_NOT_FOUND, ERRORS_VALIDATION, Page
from backend.services.container import Services

router = APIRouter(prefix="/users", tags=["users"])


@router.patch("/me", response_model=UserOut, summary="Update your display name", responses=ERRORS_AUTH)
def update_me(body: UserUpdate, user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.users.update_self(user, body.display_name)


@router.get("", response_model=Page[UserOut], summary="List users (admin)", responses=ERRORS_AUTH)
def list_users(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
               _: User = Depends(require_admin), services: Services = Depends(get_services)):
    items, total = services.users.list(limit, offset)
    return Page(items=[UserOut.model_validate(u) for u in items], total=total, limit=limit, offset=offset)


@router.get("/{user_id}", response_model=UserOut, summary="Get a user (admin)", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def get_user(user_id: str, _: User = Depends(require_admin), services: Services = Depends(get_services)):
    return services.users.get(user_id)


@router.patch("/{user_id}", response_model=UserOut, summary="Change a user's name, role or active flag (admin)",
              responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND, **ERRORS_VALIDATION})
def update_user(user_id: str, body: UserUpdate, actor: User = Depends(require_admin), services: Services = Depends(get_services)):
    return services.users.admin_update(actor, user_id, display_name=body.display_name, role=body.role, is_active=body.is_active)
