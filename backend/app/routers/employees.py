from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user, require_admin, require_manager
from app.models import AccessGrant, Employee, SystemRole
from app.schemas import AccessGrantOut, EmployeeCreate, EmployeeOut
from app.security import hash_password
from app.services import audit

router = APIRouter(prefix="/api/employees", tags=["employees"])


@router.get("", response_model=list[EmployeeOut])
def list_employees(user: Employee = Depends(require_manager), db: Session = Depends(get_db)):
    query = select(Employee).order_by(Employee.full_name)
    if user.system_role == SystemRole.MANAGER.value:
        query = query.where((Employee.manager_id == user.id) | (Employee.id == user.id))
    return db.scalars(query).all()


@router.post("", response_model=EmployeeOut, status_code=201)
def create_employee(body: EmployeeCreate, admin: Employee = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalars(select(Employee).where(Employee.email == body.email.lower())).first():
        raise HTTPException(409, "An employee with this email already exists")
    if body.manager_id is not None and db.get(Employee, body.manager_id) is None:
        raise HTTPException(422, "Manager not found")
    emp = Employee(
        email=body.email.lower(), full_name=body.full_name, department=body.department,
        job_title=body.job_title, system_role=body.system_role, manager_id=body.manager_id,
        hashed_password=hash_password(body.password),
    )
    db.add(emp)
    db.flush()
    audit.record(db, admin.email, "employee.created", "employee", emp.id,
                 {"email": emp.email, "department": emp.department, "system_role": emp.system_role})
    db.commit()
    return emp


@router.get("/me/grants", response_model=list[AccessGrantOut])
def my_grants(user: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.scalars(
        select(AccessGrant).where(AccessGrant.employee_id == user.id, AccessGrant.active.is_(True))
    ).all()


@router.get("/{employee_id}", response_model=EmployeeOut)
def get_employee(employee_id: int, user: Employee = Depends(get_current_user), db: Session = Depends(get_db)):
    emp = db.get(Employee, employee_id)
    if emp is None:
        raise HTTPException(404, "Employee not found")
    allowed = (
        user.id == emp.id
        or user.system_role == SystemRole.ADMIN.value
        or (user.system_role == SystemRole.MANAGER.value and emp.manager_id == user.id)
    )
    if not allowed:
        raise HTTPException(403, "Insufficient permissions")
    return emp
