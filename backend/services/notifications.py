from backend.core.errors import NotFoundError
from backend.domain.models import Notification, User
from backend.repositories.memory import NotificationRepository, paginate
from backend.schemas.misc import NotificationOut


class NotificationService:
    def __init__(self, repo: NotificationRepository, events):
        self.repo = repo
        self.events = events

    def create(self, user_id: str, *, category: str, severity: str, title: str, message: str) -> Notification:
        n = self.repo.add(Notification(user_id=user_id, category=category, severity=severity, title=title, message=message))
        self.events.publish("notifications", NotificationOut.model_validate(n).model_dump(mode="json"), user_id=user_id)
        return n

    def broadcast(self, user_ids: list[str], **kw) -> None:
        for uid in user_ids:
            self.create(uid, **kw)

    def list(self, user: User, *, unread: bool | None, category: str | None, limit: int, offset: int):
        items = self.repo.find(lambda n: n.user_id == user.id and (unread is None or n.read != unread)
                               and (category is None or n.category == category))
        items.sort(key=lambda n: n.created_at, reverse=True)
        return paginate(items, limit, offset)

    def unread_count(self, user: User) -> int:
        return self.repo.count(lambda n: n.user_id == user.id and not n.read)

    def _own(self, user: User, notification_id: str) -> Notification:
        n = self.repo.get(notification_id)
        if n is None or n.user_id != user.id:
            raise NotFoundError("Notification not found")
        return n

    def set_read(self, user: User, notification_id: str, read: bool) -> Notification:
        n = self._own(user, notification_id)
        n.read = read
        return self.repo.update(n)

    def mark_all_read(self, user: User) -> int:
        return self.repo.mark_all_read(user.id)

    def delete(self, user: User, notification_id: str) -> None:
        self.repo.delete(self._own(user, notification_id).id)
