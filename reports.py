from datetime import datetime, timezone, timedelta
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_

from app.core.database import get_db
from app.core.security import get_current_staff, require_manager
from app.models.models import (
    Staff, Transaction, TransactionItem, Product, StockMovement
)
from app.core.config import settings

router = APIRouter(prefix="/api/reports", tags=["Reports"])


@router.get("/daily")
async def daily_summary(
    date: str = Query(None, description="YYYY-MM-DD, defaults to today"),
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """
    Full daily summary:
    - Revenue, transaction count, avg basket
    - Payment method breakdown
    - Top 10 selling products
    - Low/out of stock alerts
    """
    if date:
        target = datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    else:
        target = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

    day_end = target + timedelta(days=1)

    # ── Revenue & transaction count ──
    rev_result = await db.execute(
        select(
            func.count(Transaction.id).label("count"),
            func.coalesce(func.sum(Transaction.total_amount), 0).label("revenue"),
            func.coalesce(func.avg(Transaction.total_amount), 0).label("avg"),
            func.coalesce(func.sum(Transaction.tax_amount), 0).label("tax"),
            func.coalesce(func.sum(Transaction.discount_amount), 0).label("discount"),
        ).where(
            and_(
                Transaction.created_at >= target,
                Transaction.created_at < day_end,
                Transaction.status == "completed",
            )
        )
    )
    row = rev_result.one()

    # ── Payment breakdown ──
    pay_result = await db.execute(
        select(
            Transaction.payment_method,
            func.count(Transaction.id).label("count"),
            func.sum(Transaction.total_amount).label("amount"),
        ).where(
            and_(
                Transaction.created_at >= target,
                Transaction.created_at < day_end,
                Transaction.status == "completed",
            )
        ).group_by(Transaction.payment_method)
    )
    payment_breakdown = {
        r.payment_method: {"count": r.count, "amount": round(float(r.amount or 0), 2)}
        for r in pay_result
    }

    # ── Total items sold ──
    items_result = await db.execute(
        select(func.sum(TransactionItem.quantity)).join(Transaction).where(
            and_(
                Transaction.created_at >= target,
                Transaction.created_at < day_end,
                Transaction.status == "completed",
            )
        )
    )
    total_items = items_result.scalar() or 0

    # ── Top 10 products by revenue ──
    top_result = await db.execute(
        select(
            TransactionItem.product_name,
            TransactionItem.product_id,
            func.sum(TransactionItem.quantity).label("qty"),
            func.sum(TransactionItem.line_total).label("revenue"),
        ).join(Transaction).where(
            and_(
                Transaction.created_at >= target,
                Transaction.created_at < day_end,
                Transaction.status == "completed",
            )
        ).group_by(TransactionItem.product_name, TransactionItem.product_id)
        .order_by(func.sum(TransactionItem.line_total).desc())
        .limit(10)
    )
    top_products = [
        {
            "product_id": r.product_id,
            "name": r.product_name,
            "qty_sold": int(r.qty),
            "revenue": round(float(r.revenue), 2),
        }
        for r in top_result
    ]

    # ── Stock alerts ──
    products = (await db.execute(select(Product).where(Product.is_active == True))).scalars().all()
    low_stock = [p.name for p in products if 0 < p.stock <= p.low_stock_threshold]
    out_of_stock = [p.name for p in products if p.stock == 0]

    return {
        "date": target.strftime("%Y-%m-%d"),
        "total_revenue": round(float(row.revenue), 2),
        "total_transactions": row.count,
        "avg_basket_size": round(float(row.avg), 2),
        "total_items_sold": total_items,
        "total_tax_collected": round(float(row.tax), 2),
        "total_discounts_given": round(float(row.discount), 2),
        "payment_breakdown": payment_breakdown,
        "top_products": top_products,
        "low_stock_items": low_stock,
        "out_of_stock_items": out_of_stock,
        "low_stock_count": len(low_stock),
        "out_of_stock_count": len(out_of_stock),
    }


@router.get("/sales")
async def sales_report(
    days: int = Query(7, ge=1, le=90),
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(require_manager),
):
    """Daily revenue breakdown for the last N days."""
    end = datetime.now(timezone.utc).replace(hour=23, minute=59, second=59)
    start = (end - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0)

    result = await db.execute(
        select(
            func.date_trunc("day", Transaction.created_at).label("day"),
            func.count(Transaction.id).label("txns"),
            func.sum(Transaction.total_amount).label("revenue"),
        ).where(
            and_(
                Transaction.created_at >= start,
                Transaction.status == "completed",
            )
        ).group_by("day").order_by("day")
    )

    breakdown = [
        {
            "date": r.day.strftime("%Y-%m-%d"),
            "transactions": r.txns,
            "revenue": round(float(r.revenue or 0), 2),
        }
        for r in result
    ]

    total_rev = sum(d["revenue"] for d in breakdown)
    total_txns = sum(d["transactions"] for d in breakdown)

    return {
        "period_days": days,
        "total_revenue": round(total_rev, 2),
        "total_transactions": total_txns,
        "avg_daily_revenue": round(total_rev / max(len(breakdown), 1), 2),
        "daily_breakdown": breakdown,
    }


@router.get("/inventory")
async def inventory_report(
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """Full inventory valuation report."""
    products = (await db.execute(
        select(Product).where(Product.is_active == True).order_by(Product.name)
    )).scalars().all()

    items = []
    total_value = 0
    for p in products:
        value = float(p.price) * p.stock
        total_value += value
        status = "out" if p.stock == 0 else ("low" if p.stock <= p.low_stock_threshold else "ok")
        items.append({
            "id": p.id, "name": p.name, "barcode": p.barcode,
            "price": float(p.price), "stock": p.stock,
            "stock_status": status,
            "stock_value": round(value, 2),
            "emoji": p.emoji,
        })

    return {
        "total_products": len(items),
        "total_inventory_value": round(total_value, 2),
        "out_of_stock_count": sum(1 for i in items if i["stock_status"] == "out"),
        "low_stock_count": sum(1 for i in items if i["stock_status"] == "low"),
        "products": items,
    }


@router.get("/staff-performance")
async def staff_performance(
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(require_manager),
):
    """Revenue and transaction count per cashier."""
    result = await db.execute(
        select(
            Transaction.cashier_id,
            func.count(Transaction.id).label("txns"),
            func.sum(Transaction.total_amount).label("revenue"),
            func.avg(Transaction.total_amount).label("avg_basket"),
        ).where(Transaction.status == "completed")
        .group_by(Transaction.cashier_id)
    )

    rows = []
    for r in result:
        s = await db.get(Staff, r.cashier_id)
        rows.append({
            "staff_id": r.cashier_id,
            "name": s.name if s else "Unknown",
            "role": s.role if s else "",
            "total_transactions": r.txns,
            "total_revenue": round(float(r.revenue or 0), 2),
            "avg_basket_size": round(float(r.avg_basket or 0), 2),
        })

    rows.sort(key=lambda x: x["total_revenue"], reverse=True)
    return rows
