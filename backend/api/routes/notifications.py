from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status

from backend.api.deps import current_user, get_services
from backend.domain.models import User
from backend.schemas.common import ERRORS_AUTH, ERRORS_NOT_FOUND, ApiModel, Message, Page
from backend.schemas.misc import NotificationOut, NotificationUpdate
from backend.services.container import Services

router = APIRouter(prefix="/notifications", tags=["notifications"])


class UnreadCount(ApiModel):
    unread: int


@router.get("", response_model=Page[NotificationOut], summary="Your notifications, newest first", responses=ERRORS_AUTH)
def list_notifications(unread: bool | None = None, category: Literal["trade", "signal", "risk", "system"] | None = None,
                       limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                       user: User = Depends(current_user), services: Services = Depends(get_services)):
    items, total = services.notifications.list(user, unread=unread, category=category, limit=limit, offset=offset)
    return Page(items=[NotificationOut.model_validate(n) for n in items], total=total, limit=limit, offset=offset)


@router.get("/unread-count", response_model=UnreadCount, summary="Number of unread notifications", responses=ERRORS_AUTH)
def unread_count(user: User = Depends(current_user), services: Services = Depends(get_services)):
    return UnreadCount(unread=services.notifications.unread_count(user))


@router.post("/read-all", response_model=Message, summary="Mark all as read", responses=ERRORS_AUTH)
def read_all(user: User = Depends(current_user), services: Services = Depends(get_services)):
    return Message(message=f"Marked {services.notifications.mark_all_read(user)} as read")


@router.patch("/{notification_id}", response_model=NotificationOut, summary="Mark read or unread", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def update(notification_id: str, body: NotificationUpdate, user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.notifications.set_read(user, notification_id, body.read)


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def delete(notification_id: str, user: User = Depends(current_user), services: Services = Depends(get_services)):
    services.notifications.delete(user, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
