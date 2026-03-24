from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import (
    get_current_staff, require_manager, require_admin, hash_password
)
from app.models.models import Staff
from app.schemas.schemas import (
    StaffCreate, StaffUpdate, StaffResponse, MessageOut
)

router = APIRouter(prefix="/api/staff", tags=["Staff"])


@router.get("", response_model=list[StaffResponse])
async def list_staff(
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(require_manager),
):
    result = await db.execute(select(Staff).order_by(Staff.name))
    return result.scalars().all()


@router.get("/{staff_id}", response_model=StaffResponse)
async def get_staff(
    staff_id: str,
    db: AsyncSession = Depends(get_db),
    current: Staff = Depends(get_current_staff),
):
    # Staff can view their own record; managers can view all
    if staff_id != current.id and current.role not in ("manager", "admin"):
        raise HTTPException(403, "Access denied")
    s = await db.get(Staff, staff_id)
    if not s:
        raise HTTPException(404, "Staff not found")
    return s


@router.post("", response_model=StaffResponse, status_code=201)
async def create_staff(
    data: StaffCreate,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(require_manager),
):
    """Create a new staff account. Manager required."""
    existing = await db.execute(select(Staff).where(Staff.email == data.email))
    if existing.scalar_one_or_none():
        raise HTTPException(409, "Email already in use")

    s = Staff(
        name=data.name, email=data.email,
        hashed_password=hash_password(data.password),
        role=data.role, pin=data.pin,
    )
    db.add(s)
    await db.flush()
    return s


@router.patch("/{staff_id}", response_model=StaffResponse)
async def update_staff(
    staff_id: str,
    data: StaffUpdate,
    db: AsyncSession = Depends(get_db),
    current: Staff = Depends(get_current_staff),
):
    """Update staff details. Staff can update their own PIN; managers can update everything."""
    s = await db.get(Staff, staff_id)
    if not s:
        raise HTTPException(404, "Staff not found")

    # Non-managers can only update their own PIN
    if current.role not in ("manager", "admin") and current.id != staff_id:
        raise HTTPException(403, "Access denied")

    # Only admins can change roles
    if data.role and current.role != "admin":
        raise HTTPException(403, "Only admins can change roles")

    for field, value in data.model_dump(exclude_none=True).items():
        setattr(s, field, value)
    return s


@router.delete("/{staff_id}", response_model=MessageOut)
async def deactivate_staff(
    staff_id: str,
    db: AsyncSession = Depends(get_db),
    current: Staff = Depends(require_admin),
):
    """Deactivate (soft-delete) a staff account. Admin only."""
    if staff_id == current.id:
        raise HTTPException(400, "You cannot deactivate your own account")
    s = await db.get(Staff, staff_id)
    if not s:
        raise HTTPException(404, "Staff not found")
    s.is_active = False
    return {"message": f"{s.name}'s account has been deactivated"}


@router.get("/{staff_id}/sales-summary")
async def staff_sales_summary(
    staff_id: str,
    db: AsyncSession = Depends(get_db),
    current: Staff = Depends(get_current_staff),
):
    """Get a summary of a staff member's sales performance."""
    from app.models.models import Transaction
    from sqlalchemy import func

    if staff_id != current.id and current.role not in ("manager", "admin"):
        raise HTTPException(403, "Access denied")

    result = await db.execute(
        select(
            func.count(Transaction.id).label("total_txns"),
            func.sum(Transaction.total_amount).label("total_revenue"),
            func.avg(Transaction.total_amount).label("avg_basket"),
        ).where(
            Transaction.cashier_id == staff_id,
            Transaction.status == "completed",
        )
    )
    row = result.one()
    return {
        "staff_id": staff_id,
        "total_transactions": row.total_txns or 0,
        "total_revenue": round(float(row.total_revenue or 0), 2),
        "avg_basket_size": round(float(row.avg_basket or 0), 2),
    }
