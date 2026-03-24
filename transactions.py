from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.security import get_current_staff, require_manager
from app.core.config import settings
from app.models.models import (
    Staff, Product, Customer, Transaction,
    TransactionItem, StockMovement
)
from app.schemas.schemas import (
    CheckoutRequest, TransactionResponse,
    TransactionItemResponse, MessageOut
)

router = APIRouter(prefix="/api/transactions", tags=["Transactions"])


async def _next_txn_number(db: AsyncSession) -> str:
    result = await db.execute(select(func.count(Transaction.id)))
    count = result.scalar() or 0
    return f"TXN-{str(count + 1).zfill(4)}"


def _loyalty_discount(tier: str) -> float:
    return {
        "gold":   settings.GOLD_DISCOUNT,
        "silver": settings.SILVER_DISCOUNT,
        "bronze": settings.BRONZE_DISCOUNT,
    }.get(tier, 0)


def _compute_tier(points: int) -> str:
    if points >= settings.GOLD_THRESHOLD:
        return "gold"
    if points >= settings.SILVER_THRESHOLD:
        return "silver"
    return "bronze"


def _build_response(txn: Transaction) -> TransactionResponse:
    return TransactionResponse(
        id=txn.id,
        txn_number=txn.txn_number,
        cashier_id=txn.cashier_id,
        cashier_name=txn.cashier.name if txn.cashier else "",
        customer_id=txn.customer_id,
        customer_name=txn.customer.name if txn.customer else None,
        subtotal=float(txn.subtotal),
        tax_amount=float(txn.tax_amount),
        discount_amount=float(txn.discount_amount),
        total_amount=float(txn.total_amount),
        payment_method=txn.payment_method,
        amount_tendered=float(txn.amount_tendered) if txn.amount_tendered else None,
        change_given=float(txn.change_given) if txn.change_given else None,
        status=txn.status,
        items=[
            TransactionItemResponse(
                id=i.id, product_id=i.product_id,
                product_name=i.product_name, product_barcode=i.product_barcode,
                unit_price=float(i.unit_price), quantity=i.quantity,
                line_total=float(i.line_total),
            ) for i in txn.items
        ],
        created_at=txn.created_at,
    )


# ── Checkout ──────────────────────────────────────────────────────────────────
@router.post("", response_model=TransactionResponse, status_code=201)
async def checkout(
    data: CheckoutRequest,
    db: AsyncSession = Depends(get_db),
    staff: Staff = Depends(get_current_staff),
):
    """
    Process a sale:
    1. Validate stock for all items
    2. Calculate subtotal, tax, loyalty discount
    3. Deduct stock and log movements
    4. Award loyalty points to customer
    5. Persist transaction and items
    6. Return full receipt data
    """
    # ── 1. Validate all products ──
    resolved = []
    for item in data.items:
        p = await db.get(Product, item.product_id)
        if not p or not p.is_active:
            raise HTTPException(404, f"Product {item.product_id} not found")
        if p.stock < item.quantity:
            raise HTTPException(
                400,
                f"Insufficient stock for '{p.name}': requested {item.quantity}, available {p.stock}"
            )
        resolved.append((p, item.quantity))

    # ── 2. Calculate totals ──
    subtotal = sum(float(p.price) * qty for p, qty in resolved)
    tax = round(subtotal * settings.TAX_RATE, 2)

    discount = 0.0
    customer = None
    if data.customer_id:
        customer = await db.get(Customer, data.customer_id)
        if customer:
            discount = round(subtotal * _loyalty_discount(customer.tier), 2)

    total = round(subtotal + tax - discount, 2)

    # ── 3. Cash change calculation ──
    change = None
    if data.payment_method == "cash" and data.amount_tendered is not None:
        if data.amount_tendered < total:
            raise HTTPException(400, f"Insufficient cash tendered: ${data.amount_tendered:.2f} for total ${total:.2f}")
        change = round(data.amount_tendered - total, 2)

    # ── 4. Create transaction ──
    txn_number = await _next_txn_number(db)
    txn = Transaction(
        txn_number=txn_number,
        cashier_id=staff.id,
        customer_id=data.customer_id,
        subtotal=subtotal,
        tax_amount=tax,
        discount_amount=discount,
        total_amount=total,
        payment_method=data.payment_method,
        amount_tendered=data.amount_tendered,
        change_given=change,
        notes=data.notes,
    )
    db.add(txn)
    await db.flush()

    # ── 5. Create items, deduct stock, log movements ──
    for p, qty in resolved:
        db.add(TransactionItem(
            transaction_id=txn.id,
            product_id=p.id,
            product_name=p.name,
            product_barcode=p.barcode,
            unit_price=float(p.price),
            quantity=qty,
            line_total=round(float(p.price) * qty, 2),
        ))
        db.add(StockMovement(
            product_id=p.id,
            staff_id=staff.id,
            movement_type="sale",
            quantity_change=-qty,
            quantity_before=p.stock,
            quantity_after=p.stock - qty,
            reference_id=txn.id,
        ))
        p.stock -= qty

    # ── 6. Award loyalty points ──
    if customer:
        earned = int(subtotal * settings.LOYALTY_POINTS_PER_DOLLAR)
        customer.loyalty_points += earned
        customer.total_visits += 1
        customer.total_spent = float(customer.total_spent) + total
        customer.tier = _compute_tier(customer.loyalty_points)

    await db.flush()

    # Load relationships for response
    txn.cashier = staff
    txn.customer = customer
    result = await db.execute(
        select(TransactionItem).where(TransactionItem.transaction_id == txn.id)
    )
    txn.items = result.scalars().all()

    return _build_response(txn)


# ── Get Single ────────────────────────────────────────────────────────────────
@router.get("/{txn_id}", response_model=TransactionResponse)
async def get_transaction(
    txn_id: str,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    txn = await db.get(Transaction, txn_id)
    if not txn:
        raise HTTPException(404, "Transaction not found")

    txn.cashier = await db.get(Staff, txn.cashier_id)
    txn.customer = await db.get(Customer, txn.customer_id) if txn.customer_id else None
    result = await db.execute(
        select(TransactionItem).where(TransactionItem.transaction_id == txn.id)
    )
    txn.items = result.scalars().all()
    return _build_response(txn)


# ── List / History ────────────────────────────────────────────────────────────
@router.get("")
async def list_transactions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    cashier_id: str = Query(None),
    date_from: str = Query(None),
    date_to: str = Query(None),
    status: str = Query(None),
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """List transaction history with filters."""
    query = select(Transaction)
    if cashier_id:
        query = query.where(Transaction.cashier_id == cashier_id)
    if status:
        query = query.where(Transaction.status == status)

    total_result = await db.execute(select(func.count(Transaction.id)))
    total = total_result.scalar() or 0

    result = await db.execute(
        query.order_by(Transaction.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    txns = result.scalars().all()

    items = []
    for txn in txns:
        txn.cashier = await db.get(Staff, txn.cashier_id)
        txn.customer = await db.get(Customer, txn.customer_id) if txn.customer_id else None
        items_result = await db.execute(
            select(TransactionItem).where(TransactionItem.transaction_id == txn.id)
        )
        txn.items = items_result.scalars().all()
        items.append(_build_response(txn))

    return {
        "items": items, "total": total,
        "page": page, "page_size": page_size,
        "has_next": total > page * page_size,
    }


# ── Void Transaction ──────────────────────────────────────────────────────────
@router.post("/{txn_id}/void", response_model=MessageOut)
async def void_transaction(
    txn_id: str,
    db: AsyncSession = Depends(get_db),
    staff: Staff = Depends(require_manager),
):
    """
    Void a transaction — restores stock for all items.
    Manager required.
    """
    txn = await db.get(Transaction, txn_id)
    if not txn:
        raise HTTPException(404, "Transaction not found")
    if txn.status != "completed":
        raise HTTPException(400, f"Cannot void a transaction with status '{txn.status}'")

    result = await db.execute(
        select(TransactionItem).where(TransactionItem.transaction_id == txn_id)
    )
    items = result.scalars().all()

    for item in items:
        p = await db.get(Product, item.product_id)
        if p:
            db.add(StockMovement(
                product_id=p.id, staff_id=staff.id,
                movement_type="void",
                quantity_change=item.quantity,
                quantity_before=p.stock,
                quantity_after=p.stock + item.quantity,
                reference_id=txn_id,
            ))
            p.stock += item.quantity

    txn.status = "voided"
    return {"message": f"Transaction {txn.txn_number} voided. Stock restored."}
