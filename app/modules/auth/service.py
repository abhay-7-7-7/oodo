from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import create_access_token, verify_password
from app.core.types import normalize_phone
from app.modules.auth.models import User, UserRole
from app.modules.auth.schemas import OTPRequestResponse, TokenResponse, UserOut


def staff_login(db: Session, email: str, password: str) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if user is None or not user.password_hash or not verify_password(password, user.password_hash):
        raise UnauthorizedError("Invalid email or password")
    if not user.is_active:
        raise UnauthorizedError("User account is inactive")
    if user.role not in {
        UserRole.OWNER.value,
        UserRole.MANAGER.value,
        UserRole.OPERATOR.value,
        UserRole.MECHANIC.value,
    }:
        raise ForbiddenError("Only staff accounts can log in with email and password")
    token = create_access_token(user.id, user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))


def request_otp(db: Session, phone: str) -> OTPRequestResponse:
    normalized = normalize_phone(phone)
    user = db.scalar(select(User).where(User.phone == normalized))
    if user is None or not user.is_active:
        raise UnauthorizedError("No active account found for this phone number")
    if user.role not in {UserRole.FARMER.value, UserRole.OPERATOR.value}:
        raise ForbiddenError("OTP login is available for farmers and operators only")
    return OTPRequestResponse(
        phone=normalized,
        sent=True,
        message="OTP sent (use configured DEV_FIXED_OTP in development)",
    )


def verify_otp(db: Session, phone: str, otp: str) -> TokenResponse:
    settings = get_settings()
    normalized = normalize_phone(phone)
    if otp.strip() != settings.dev_fixed_otp:
        raise UnauthorizedError("Invalid OTP")
    user = db.scalar(select(User).where(User.phone == normalized))
    if user is None or not user.is_active:
        raise UnauthorizedError("No active account found for this phone number")
    if user.role not in {UserRole.FARMER.value, UserRole.OPERATOR.value}:
        raise ForbiddenError("OTP login is available for farmers and operators only")
    token = create_access_token(user.id, user.role)
    return TokenResponse(access_token=token, user=UserOut.model_validate(user))
