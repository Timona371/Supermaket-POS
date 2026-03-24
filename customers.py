from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_

from app.core.database import get_db
from app.core.security import get_current_staff
from app.models.models import Staff, Customer
from app.schemas.schemas import (
    CustomerCreate, CustomerUpdate, CustomerResponse, MessageOut
)

router = APIRouter(prefix="/api/customers", tags=["Customers"])


@router.get("", response_model=list[CustomerResponse])
async def list_customers(
    q: str = Query(None),
    tier: str = Query(None),
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """List customers with optional search by name or phone."""
    query = select(Customer)
    if q:
        query = query.where(
            or_(
                Customer.name.ilike(f"%{q}%"),
                Customer.phone.ilike(f"%{q}%"),
            )
        )
    if tier:
        query = query.where(Customer.tier == tier)

    result = await db.execute(query.order_by(Customer.loyalty_points.desc()))
    return result.scalars().all()


@router.get("/lookup/{phone}", response_model=CustomerResponse)
async def lookup_by_phone(
    phone: str,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """Look up a customer by phone number — used at checkout for loyalty."""
    result = await db.execute(
        select(Customer).where(Customer.phone == phone)
    )
    c = result.scalar_one_or_none()
    if not c:
        raise HTTPException(404, "No loyalty member with that phone number")
    return c


@router.get("/{customer_id}", response_model=CustomerResponse)
async def get_customer(
    customer_id: str,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    c = await db.get(Customer, customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    return c


@router.post("", response_model=CustomerResponse, status_code=201)
async def create_customer(
    data: CustomerCreate,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """Enrol a new loyalty member."""
    existing = await db.execute(
        select(Customer).where(Customer.phone == data.phone)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(409, "A customer with this phone number already exists")

    c = Customer(name=data.name, phone=data.phone, email=data.email)
    db.add(c)
    await db.flush()
    return c


@router.patch("/{customer_id}", response_model=CustomerResponse)
async def update_customer(
    customer_id: str,
    data: CustomerUpdate,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    c = await db.get(Customer, customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    for field, value in data.model_dump(exclude_none=True).items():
        setattr(c, field, value)
    return c


@router.post("/{customer_id}/points/redeem", response_model=CustomerResponse)
async def redeem_points(
    customer_id: str,
    points: int,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """Manually redeem loyalty points (e.g. for a discount voucher)."""
    c = await db.get(Customer, customer_id)
    if not c:
        raise HTTPException(404, "Customer not found")
    if points > c.loyalty_points:
        raise HTTPException(400, f"Insufficient points: has {c.loyalty_points}, requested {points}")
    c.loyalty_points -= points
    return c


@router.get("/{customer_id}/history")
async def get_purchase_history(
    customer_id: str,
    limit: int = 20,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """Get a customer's purchase history."""
    from app.models.models import Transaction
    result = await db.execute(
        select(Transaction)
        .where(Transaction.customer_id == customer_id, Transaction.status == "completed")
        .order_by(Transaction.created_at.desc())
        .limit(limit)
    )
    txns = result.scalars().all()
    return [
        {
            "id": t.id, "txn_number": t.txn_number,
            "total": float(t.total_amount),
            "payment_method": t.payment_method,
            "created_at": t.created_at,
        }
        for t in txns
    ]
