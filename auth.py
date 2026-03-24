from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.security import (
    verify_password, create_access_token,
    hash_password, get_current_staff
)
from app.models.models import Staff
from app.schemas.schemas import (
    LoginRequest, TokenResponse, StaffCreate,
    StaffResponse, PinLoginRequest, MessageOut
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.post("/login", response_model=TokenResponse)
async def login(data: LoginRequest, db: AsyncSession = Depends(get_db)):
    """
    Staff login with email + password.
    Returns JWT valid for one 8-hour shift.
    """
    result = await db.execute(select(Staff).where(Staff.email == data.email))
    staff = result.scalar_one_or_none()

    if not staff or not verify_password(data.password, staff.hashed_password):
        raise HTTPException(status_code=401, detail="Incorrect email or password")
    if not staff.is_active:
        raise HTTPException(status_code=403, detail="Account deactivated")

    staff.last_login = datetime.now(timezone.utc)
    token = create_access_token(staff.id, staff.role)

    return TokenResponse(
        access_token=token,
        staff=StaffResponse.model_validate(staff),
    )


@router.post("/login/pin", response_model=TokenResponse)
async def login_pin(data: PinLoginRequest, db: AsyncSession = Depends(get_db)):
    """Quick PIN login for cashiers at the POS terminal."""
    result = await db.execute(
        select(Staff).where(Staff.pin == data.pin, Staff.is_active == True)
    )
    staff = result.scalar_one_or_none()
    if not staff:
        raise HTTPException(status_code=401, detail="Invalid PIN")

    staff.last_login = datetime.now(timezone.utc)
    token = create_access_token(staff.id, staff.role)
    return TokenResponse(
        access_token=token,
        staff=StaffResponse.model_validate(staff),
    )


@router.get("/me", response_model=StaffResponse)
async def get_me(current: Staff = Depends(get_current_staff)):
    return current


@router.post("/setup", response_model=StaffResponse, status_code=201)
async def first_time_setup(data: StaffCreate, db: AsyncSession = Depends(get_db)):
    """
    Create the first admin account.
    Only works when zero staff exist in the database.
    """
    count = (await db.execute(select(Staff))).scalars().all()
    if count:
        raise HTTPException(status_code=403, detail="Setup already complete. Use /staff endpoint.")

    staff = Staff(
        name=data.name,
        email=data.email,
        hashed_password=hash_password(data.password),
        role="admin",
        pin=data.pin,
    )
    db.add(staff)
    await db.flush()
    return StaffResponse.model_validate(staff)
