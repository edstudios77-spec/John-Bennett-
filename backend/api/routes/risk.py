from fastapi import APIRouter, Depends, Request

from backend.api.deps import client_ip, current_user, get_services, require_admin, require_trader
from backend.domain.models import User
from backend.schemas.common import ERRORS_AUTH, ERRORS_NOT_FOUND, ERRORS_VALIDATION, ErrorResponse
from backend.schemas.risk import (
    EmergencyEngageRequest, EmergencyReleaseRequest, EmergencyStopOut, PositionSizeRequest, PositionSizeResult, RiskProfile,
)
from backend.services.container import Services

router = APIRouter(prefix="/risk", tags=["risk"])
CONFLICT = {409: {"model": ErrorResponse, "description": "Already in that state"}}


@router.get("/profile", response_model=RiskProfile, summary="Your risk profile", responses=ERRORS_AUTH)
def get_profile(user: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.risk.get_profile(user)


@router.put("/profile", response_model=RiskProfile, summary="Replace your risk profile", responses={**ERRORS_AUTH, **ERRORS_VALIDATION})
def put_profile(body: RiskProfile, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.risk.save_profile(user, body)


@router.post("/position-size", response_model=PositionSizeResult,
             summary="Lot size that risks a given % of equity at a given stop distance",
             responses={**ERRORS_AUTH, **ERRORS_NOT_FOUND, **ERRORS_VALIDATION})
def position_size(body: PositionSizeRequest, _: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.risk.position_size(body)


@router.get("/emergency-stop", response_model=EmergencyStopOut, summary="Emergency stop state", responses=ERRORS_AUTH)
def emergency_state(_: User = Depends(current_user), services: Services = Depends(get_services)):
    return services.risk.emergency_state()


@router.post("/emergency-stop/engage", response_model=EmergencyStopOut,
             summary="Engage the emergency stop: blocks all new orders", responses={**ERRORS_AUTH, **CONFLICT})
def engage(body: EmergencyEngageRequest, request: Request, user: User = Depends(require_trader), services: Services = Depends(get_services)):
    return services.risk.engage(user, body.reason, ip=client_ip(request))


@router.post("/emergency-stop/release", response_model=EmergencyStopOut,
             summary="Release the emergency stop (admin; automated trading does not restart by itself)",
             responses={**ERRORS_AUTH, **ERRORS_VALIDATION, **CONFLICT})
def release(body: EmergencyReleaseRequest, request: Request, user: User = Depends(require_admin), services: Services = Depends(get_services)):
    return services.risk.release(user, ip=client_ip(request))
