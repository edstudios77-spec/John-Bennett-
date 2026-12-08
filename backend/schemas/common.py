from datetime import datetime
from enum import Enum
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class DataSource(str, Enum):
    """Where a piece of data came from. Shown to the user so mock data is never mistaken for live data."""

    MOCK = "MOCK"  # generated in development
    MT5_DEMO = "MT5_DEMO"
    MT5_LIVE = "MT5_LIVE"
    BACKTEST = "BACKTEST"
    USER = "USER"


class ApiModel(BaseModel):
    model_config = ConfigDict(from_attributes=True, use_enum_values=True)


class Page(ApiModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class Message(ApiModel):
    message: str


class ErrorDetail(ApiModel):
    code: str = Field(examples=["NOT_FOUND"])
    message: str
    details: Any = None


class ErrorResponse(ApiModel):
    error: ErrorDetail
    request_id: str


class Sourced(ApiModel):
    """Mixin for responses carrying market or account data."""

    source: DataSource
    is_live: bool = Field(description="True only for data from a live MT5 account.")
    as_of: datetime


# Standard error responses for OpenAPI docs.
ERRORS_AUTH = {401: {"model": ErrorResponse, "description": "Not authenticated"},
               403: {"model": ErrorResponse, "description": "Not permitted"}}
ERRORS_NOT_FOUND = {404: {"model": ErrorResponse, "description": "Not found"}}
ERRORS_VALIDATION = {422: {"model": ErrorResponse, "description": "Validation failed"}}
ERRORS_NOT_AVAILABLE = {501: {"model": ErrorResponse, "description": "Arrives in a later phase"}}
