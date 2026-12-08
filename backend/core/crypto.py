"""Encryption for stored broker credentials.

MT5 passwords are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) before they reach the
database, under keys that live in the environment, never in the database. Each ciphertext also
names the record it belongs to, so a ciphertext copied onto another row fails to decrypt.
"""

import base64
import json
import logging

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

logger = logging.getLogger("backend.crypto")


class CredentialError(Exception):
    pass


class CredentialCipher:
    def __init__(self, keys: list[str]):
        if not keys:
            raise ValueError("At least one key is required")
        try:
            self._fernet = MultiFernet([Fernet(k.encode() if isinstance(k, str) else k) for k in keys])
        except (ValueError, TypeError) as e:
            raise ValueError("CREDENTIALS_KEYS must be url-safe base64 Fernet keys (Fernet.generate_key())") from e

    @classmethod
    def from_settings(cls, settings) -> "CredentialCipher":
        if settings.credentials_keys:
            keys = [k.strip() for k in settings.credentials_keys.get_secret_value().split(",") if k.strip()]
            return cls(keys)
        # Development only (production refuses to start without keys): a per-process key, so
        # passwords saved in development cannot be decrypted after a restart. Set CREDENTIALS_KEYS to keep them.
        logger.warning("CREDENTIALS_KEYS not set: using a temporary development key; stored MT5 passwords become unreadable on restart")
        return cls([Fernet.generate_key().decode()])

    @staticmethod
    def generate_key() -> str:
        return Fernet.generate_key().decode()

    def encrypt(self, secret: str, *, record_id: str) -> str:
        payload = json.dumps({"r": record_id, "s": secret}).encode()
        return self._fernet.encrypt(payload).decode()

    def decrypt(self, token: str, *, record_id: str) -> str:
        try:
            data = json.loads(self._fernet.decrypt(token.encode()))
        except (InvalidToken, ValueError) as e:
            raise CredentialError("Stored credential cannot be decrypted (wrong or rotated-out key)") from e
        if data.get("r") != record_id:
            raise CredentialError("Stored credential belongs to another record")
        return data["s"]

    def rotate(self, token: str) -> str:
        """Re-encrypt under the current primary key."""
        return self._fernet.rotate(token.encode()).decode()


def looks_encrypted(value: str) -> bool:
    try:
        return base64.urlsafe_b64decode(value.encode())[:1] == b"\x80"
    except Exception:
        return False
