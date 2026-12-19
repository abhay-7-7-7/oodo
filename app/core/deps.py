from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

import jwt
from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.core.strategies import Strategies, build_default_strategies
from app.modules.auth.models import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)

_default_strategies = build_default_strategies()


def get_strategies() -> Strategies:
    return _default_strategies


@dataclass(frozen=True)
class PaginationParams:
    limit: int
    offset: int


def get_pagination(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> PaginationParams:
    return PaginationParams(limit=limit, offset=offset)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Missing bearer token")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = UUID(str(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise UnauthorizedError("Invalid or expired token") from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("User not found or inactive")
    return user


STAFF_ROLES = (UserRole.OWNER, UserRole.MANAGER, UserRole.OPERATOR, UserRole.MECHANIC)
ADMIN_ROLES = (UserRole.OWNER, UserRole.MANAGER)


def require_roles(*allowed_roles: UserRole | str) -> Callable[..., User]:
    allowed = {r.value if isinstance(r, UserRole) else str(r) for r in allowed_roles}

    def dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            raise ForbiddenError(
                f"Role '{current_user.role}' is not permitted to perform this action"
            )
        return current_user

    return dependency
