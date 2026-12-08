"""Stored MT5 accounts.

Passwords are encrypted with CredentialCipher before they reach the database, are never
returned by the API, logged or audited, and are decrypted only by `credentials_for_connector`,
which the Phase 5 connector will call on the trading server.
"""

from __future__ import annotations

from backend.core.crypto import CredentialCipher
from backend.core.errors import NotFoundError
from backend.core.timeutil import utcnow
from backend.domain.models import User, new_id
from backend.repositories.sql import MT5AccountRepository, TableRepository
from backend.schemas.misc import MT5AccountCreate, MT5AccountOut, MT5AccountUpdate
from backend.services.audit import AuditService

MAX_ACCOUNTS_PER_USER = 20


def to_out(row: dict) -> MT5AccountOut:
    return MT5AccountOut(**{k: row[k] for k in MT5AccountOut.model_fields if k in row}, has_password=bool(row["password_ciphertext"]))


class MT5AccountService:
    def __init__(self, repo: MT5AccountRepository, logs: TableRepository, cipher: CredentialCipher, audit: AuditService):
        self.repo = repo
        self.logs = logs
        self.cipher = cipher
        self.audit = audit

    def _own(self, user: User, account_id: str) -> dict:
        row = self.repo.get(account_id)
        if row is None or row["user_id"] != user.id:  # other users' accounts look missing
            raise NotFoundError("MT5 account not found")
        return row

    def list(self, user: User) -> list[MT5AccountOut]:
        return [to_out(r) for r in self.repo.list(user_id=user.id, order_by="created_at", descending=False, limit=MAX_ACCOUNTS_PER_USER)]

    def get(self, user: User, account_id: str) -> MT5AccountOut:
        return to_out(self._own(user, account_id))

    def create(self, user: User, req: MT5AccountCreate, ip: str | None = None) -> MT5AccountOut:
        from backend.core.errors import ConflictError
        if self.repo.count(user_id=user.id) >= MAX_ACCOUNTS_PER_USER:
            raise ConflictError(f"Account limit reached ({MAX_ACCOUNTS_PER_USER})")
        account_id = new_id()
        row = self.repo.create(
            id=account_id, user_id=user.id, label=req.label.strip(), login=req.login, server=req.server,
            account_type=req.account_type, terminal_path=req.terminal_path,
            password_ciphertext=self.cipher.encrypt(req.password.get_secret_value(), record_id=account_id),
        )
        self.audit.record("mt5.account_create", actor_id=user.id, target=account_id, ip=ip,
                          login=req.login, server=req.server, account_type=req.account_type)
        return to_out(row)

    def update(self, user: User, account_id: str, req: MT5AccountUpdate, ip: str | None = None) -> MT5AccountOut:
        self._own(user, account_id)
        fields, changed = {}, []
        for k in ("label", "server", "terminal_path"):
            v = getattr(req, k)
            if v is not None:
                fields[k] = v.strip() if isinstance(v, str) else v
                changed.append(k)
        if req.password is not None:
            fields["password_ciphertext"] = self.cipher.encrypt(req.password.get_secret_value(), record_id=account_id)
            changed.append("password")
        fields["updated_at"] = utcnow()
        row = self.repo.update(account_id, **fields)
        self.audit.record("mt5.account_update", actor_id=user.id, target=account_id, ip=ip, fields=changed)
        return to_out(row)

    def delete(self, user: User, account_id: str, ip: str | None = None) -> None:
        self._own(user, account_id)
        self.repo.delete(account_id)
        self.audit.record("mt5.account_delete", actor_id=user.id, target=account_id, ip=ip)

    def connection_logs(self, user: User, account_id: str, limit: int = 50) -> list[dict]:
        self._own(user, account_id)
        return self.logs.list(mt5_account_id=account_id, order_by="created_at", limit=limit)

    # ---- server-side only: never exposed through the API ----

    def credentials_for_connector(self, account_id: str) -> dict:
        row = self.repo.get(account_id)
        if row is None:
            raise NotFoundError("MT5 account not found")
        return {"login": row["login"], "server": row["server"], "terminal_path": row["terminal_path"],
                "account_type": row["account_type"],
                "password": self.cipher.decrypt(row["password_ciphertext"], record_id=account_id)}

    def log_connection(self, account_id: str | None, user_id: str | None, *, event: str, success: bool, message: str = "",
                       terminal_build: int | None = None, latency_ms: int | None = None) -> dict:
        return self.logs.create(mt5_account_id=account_id, user_id=user_id, event=event, success=success,
                                message=message[:500], terminal_build=terminal_build, latency_ms=latency_ms)
