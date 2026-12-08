"""The interface every market/account data provider implements.

MockMarketDataProvider implements it in development. Phase 5 adds the MT5
provider. Callers never need to know which one is active, but every response
carries `source` and `is_live` so the UI can say so.
"""

from abc import ABC, abstractmethod
from datetime import datetime

from backend.schemas.account import AccountInfo, ClosedTrade, PendingOrder, Position
from backend.schemas.common import DataSource
from backend.schemas.market import Candle, Quote, SymbolSpec


class MarketDataProvider(ABC):
    source: DataSource
    is_live: bool = False

    @abstractmethod
    def list_symbols(self) -> list[SymbolSpec]: ...

    @abstractmethod
    def get_symbol(self, symbol: str) -> SymbolSpec | None: ...

    @abstractmethod
    def get_quote(self, symbol: str) -> Quote: ...

    @abstractmethod
    def get_candles(self, symbol: str, timeframe: str, count: int, end: datetime | None = None) -> list[Candle]: ...

    @abstractmethod
    def account_info(self) -> AccountInfo: ...

    @abstractmethod
    def positions(self) -> list[Position]: ...

    @abstractmethod
    def pending_orders(self) -> list[PendingOrder]: ...

    @abstractmethod
    def trade_history(self) -> list[ClosedTrade]: ...

    def tick(self) -> list[Quote]:
        """Advance simulated prices (mock only). Real providers return fresh quotes."""
        return [self.get_quote(s.symbol) for s in self.list_symbols()]
