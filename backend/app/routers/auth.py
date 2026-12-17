from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.models import Employee
from app.schemas import EmployeeOut, Token
from app.security import create_access_token, verify_password
from app.services import audit

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/token", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)) -> Token:
    """OAuth 2.0 password grant. `username` is the employee e-mail."""
    user = db.scalars(select(Employee).where(Employee.email == form.username.lower())).first()
    if user is None or not user.is_active or not verify_password(form.password, user.hashed_password):
        audit.record(db, form.username, "auth.login_failed", "employee", None, {})
        db.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password",
                            headers={"WWW-Authenticate": "Bearer"})
    audit.record(db, user.email, "auth.login", "employee", user.id, {})
    db.commit()
    return Token(access_token=create_access_token(str(user.id), {"role": user.system_role, "email": user.email}))


@router.get("/me", response_model=EmployeeOut)
def me(user: Employee = Depends(get_current_user)) -> Employee:
    return user
