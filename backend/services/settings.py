from backend.core.config import Settings
from backend.domain.models import User
from backend.repositories.sql import SystemSettingsRepository, UserPreferencesRepository
from backend.schemas.misc import SystemInfo, SystemSettings, SystemSettingsUpdate, UserSettings
from backend.services.audit import AuditService
from backend.services.market import MarketService

SYSTEM_KEY = "__system__"


class SettingsService:
    def __init__(self, settings: Settings, user_settings: UserPreferencesRepository, system: SystemSettingsRepository,
                 market: MarketService, audit: AuditService):
        self.settings = settings
        self.user_settings = user_settings
        self.system = system
        self.market = market
        self.audit = audit

    def get_user(self, user: User) -> UserSettings:
        stored = self.user_settings.get(user.id)
        return UserSettings.model_validate(stored) if stored else UserSettings()

    def save_user(self, user: User, data: UserSettings) -> UserSettings:
        data.default_symbol = self.market.symbol(data.default_symbol).symbol
        self.user_settings.put(user.id, data.model_dump(mode="json"))
        return data

    def get(self) -> SystemSettings:
        stored = self.system.get(SYSTEM_KEY)
        if stored is None:
            return SystemSettings(allow_registration=self.settings.allow_registration)
        return SystemSettings.model_validate(stored)

    def info(self) -> SystemInfo:
        return SystemInfo(environment=self.settings.app_env.value, data_mode=self.settings.data_mode.value,
                          live_trading_enabled=self.settings.live_trading_enabled, settings=self.get())

    def update(self, actor: User, data: SystemSettingsUpdate) -> SystemInfo:
        current = self.get().model_dump()
        changes = {k: v for k, v in data.model_dump(exclude_unset=True).items() if v is not None and current.get(k) != v}
        current.update(changes)
        self.system.put(SYSTEM_KEY, current, updated_by=actor.id)
        self.audit.record("system.settings_update", actor_id=actor.id, target="system", changes=changes)
        return self.info()
