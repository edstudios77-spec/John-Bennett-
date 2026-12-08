import pytest
from pydantic import ValidationError

from backend.core.config import Settings


def test_cors_origins_are_split_and_trimmed():
    s = Settings(_env_file=None, cors_origins=" http://a.test , http://b.test,, ")
    assert s.cors_origin_list == ["http://a.test", "http://b.test"]


def test_invalid_log_level_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="noisy")


def test_invalid_environment_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="moon")


def test_live_trading_flag_read_from_env(monkeypatch):
    monkeypatch.setenv("LIVE_TRADING_ENABLED", "true")
    assert Settings(_env_file=None).live_trading_enabled is True
