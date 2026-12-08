import logging

from backend.core.context import request_id_var
from backend.domain.models import AuditEntry
from backend.repositories.memory import AuditRepository, paginate

logger = logging.getLogger("backend.audit")


class AuditService:
    """Append-only record of security- and trading-relevant actions."""

    def __init__(self, repo: AuditRepository):
        self.repo = repo

    def record(self, action: str, *, actor_id: str | None, target: str | None = None, outcome: str = "success",
               ip: str | None = None, **details) -> AuditEntry:
        entry = AuditEntry(action=action, actor_id=actor_id, target=target, outcome=outcome,
                           details=details, ip=ip, request_id=request_id_var.get())
        self.repo.add(entry)
        logger.info("audit %s %s", action, outcome, extra={"audit_action": action, "actor_id": actor_id, "target": target, "outcome": outcome})
        return entry

    def list(self, *, action: str | None = None, actor_id: str | None = None, limit: int = 50, offset: int = 0):
        items = self.repo.find(lambda e: (action is None or e.action.startswith(action)) and (actor_id is None or e.actor_id == actor_id))
        items.sort(key=lambda e: e.created_at, reverse=True)
        return paginate(items, limit, offset)
