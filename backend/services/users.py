from backend.core.errors import PermissionDeniedError, ValidationFailedError
from backend.core.timeutil import utcnow
from backend.domain.models import Role, User
from backend.repositories.memory import SessionRepository, UserRepository, paginate
from backend.services.audit import AuditService


class UserService:
    def __init__(self, users: UserRepository, sessions: SessionRepository, audit: AuditService):
        self.users = users
        self.sessions = sessions
        self.audit = audit

    def list(self, limit: int, offset: int):
        return paginate(sorted(self.users.find(), key=lambda u: u.created_at), limit, offset)

    def get(self, user_id: str) -> User:
        return self.users.require(user_id)

    def update_self(self, user: User, display_name: str | None) -> User:
        if display_name is not None:
            user.display_name = display_name.strip()
            user = self.users.update(user)
        return user

    def admin_update(self, actor: User, user_id: str, *, display_name=None, role: Role | None = None, is_active=None) -> User:
        target = self.users.require(user_id)
        role = Role(role) if role is not None else None  # request schemas deliver enum values as strings
        changes = {}
        if target.id == actor.id and (role not in (None, target.role) or is_active is False):
            raise PermissionDeniedError("You cannot change your own role or deactivate yourself")
        removing_admin = target.role == Role.ADMIN and ((role is not None and role != Role.ADMIN) or is_active is False)
        if removing_admin and self.users.count(lambda u: u.role == Role.ADMIN and u.is_active) <= 1:
            raise ValidationFailedError("At least one active administrator is required")
        if display_name is not None:
            target.display_name, changes["display_name"] = display_name.strip(), display_name.strip()
        if role is not None and role != target.role:
            changes["role"] = {"from": target.role.value, "to": role.value}
            target.role = role
        if is_active is not None and is_active != target.is_active:
            changes["is_active"] = is_active
            target.is_active = is_active
            if not is_active:
                self.sessions.revoke_user(target.id, utcnow())
        target = self.users.update(target)
        self.audit.record("user.update", actor_id=actor.id, target=target.id, **changes)
        return target
