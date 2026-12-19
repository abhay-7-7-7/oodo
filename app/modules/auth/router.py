from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.modules.auth import service
from app.modules.auth.models import User
from app.modules.auth.schemas import (
    OTPRequest,
    OTPRequestResponse,
    OTPVerifyRequest,
    StaffLoginRequest,
    TokenResponse,
    UserOut,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/staff/login", response_model=TokenResponse)
def staff_login(payload: StaffLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return service.staff_login(db, payload.email, payload.password)


@router.post("/otp/request", response_model=OTPRequestResponse)
def otp_request(payload: OTPRequest, db: Session = Depends(get_db)) -> OTPRequestResponse:
    return service.request_otp(db, payload.phone)


@router.post("/otp/verify", response_model=TokenResponse)
def otp_verify(payload: OTPVerifyRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return service.verify_otp(db, payload.phone, payload.otp)


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)
