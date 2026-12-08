from fastapi import APIRouter, Depends, Response, status

from backend.api.deps import current_user, get_services, require_trader
from backend.domain.models import User
from backend.schemas.common import ERRORS_AUTH, ERRORS_NOT_FOUND, ERRORS_VALIDATION, ErrorResponse
from backend.schemas.strategy import StrategyActivation, StrategyVersionOut, StrategyCreate, StrategyOut, StrategyUpdate
from backend.services.container import Services

router = APIRouter(prefix="/strategies", tags=["strategies"])
WRITE_ERRORS = {**ERRORS_AUTH, **ERRORS_NOT_FOUND, **ERRORS_VALIDATION, 409: {"model": ErrorResponse, "description": "Name taken"}}


@router.get("", response_model=list[StrategyOut], summary="Your strategies", responses=ERRORS_AUTH)
def list_strategies(user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.strategies.list(user)


@router.post("", response_model=StrategyOut, status_code=status.HTTP_201_CREATED, summary="Create a strategy", responses=WRITE_ERRORS)
def create_strategy(body: StrategyCreate, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.strategies.create(user, body)


@router.get("/{strategy_id}", response_model=StrategyOut, summary="Get a strategy", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def get_strategy(strategy_id: str, user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.strategies.get(user, strategy_id)


@router.patch("/{strategy_id}", response_model=StrategyOut, summary="Update a strategy", responses=WRITE_ERRORS)
def update_strategy(strategy_id: str, body: StrategyUpdate, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.strategies.update(user, strategy_id, body)


@router.post("/{strategy_id}/activation", response_model=StrategyOut,
             summary="Activate or deactivate a strategy (signals start in Phase 7; orders always pass the risk manager)",
             responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def set_activation(strategy_id: str, body: StrategyActivation, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.strategies.set_active(user, strategy_id, body.active)


@router.delete("/{strategy_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a strategy", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def delete_strategy(strategy_id: str, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    services.strategies.delete(user, strategy_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{strategy_id}/versions", response_model=list[StrategyVersionOut],
            summary="Every saved version of the strategy's parameters, newest first", responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND})
def strategy_versions(strategy_id: str, user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.strategies.versions(user, strategy_id)
