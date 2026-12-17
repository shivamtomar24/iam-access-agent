"""FastAPI dependencies: current user + RBAC guards."""
from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Employee, SystemRole
from app.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> Employee:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise credentials_error from None
    user = db.get(Employee, user_id)
    if user is None or not user.is_active:
        raise credentials_error from None
    return user


def require_roles(*roles: SystemRole) -> Callable[..., Employee]:
    allowed = {r.value for r in roles}

    def checker(user: Employee = Depends(get_current_user)) -> Employee:
        if user.system_role not in allowed:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return checker


require_manager = require_roles(SystemRole.MANAGER, SystemRole.ADMIN)
require_admin = require_roles(SystemRole.ADMIN)
