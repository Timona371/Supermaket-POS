from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_

from app.core.database import get_db
from app.core.security import get_current_staff, require_manager
from app.models.models import Staff, Product, Category, StockMovement
from app.schemas.schemas import (
    ProductCreate, ProductUpdate, ProductResponse,
    StockAdjustment, CategoryCreate, CategoryResponse, MessageOut
)

router = APIRouter(prefix="/api/products", tags=["Products"])


def _stock_status(p: Product) -> str:
    if p.stock == 0:
        return "out"
    if p.stock <= p.low_stock_threshold:
        return "low"
    return "ok"


def _to_response(p: Product) -> ProductResponse:
    return ProductResponse(
        id=p.id, name=p.name, barcode=p.barcode,
        price=float(p.price), stock=p.stock,
        low_stock_threshold=p.low_stock_threshold,
        category_id=p.category_id,
        category=p.category_rel.name if p.category_rel else None,
        emoji=p.emoji, is_active=p.is_active,
        stock_status=_stock_status(p),
        created_at=p.created_at,
    )


# ── List / Search ─────────────────────────────────────────────────────────────
@router.get("", response_model=list[ProductResponse])
async def list_products(
    q: str = Query(None),
    category: str = Query(None),
    stock_status: str = Query(None),  # ok / low / out
    active_only: bool = True,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """List all products with optional search, category, and stock filters."""
    query = select(Product)
    if active_only:
        query = query.where(Product.is_active == True)
    if q:
        query = query.where(
            or_(
                Product.name.ilike(f"%{q}%"),
                Product.barcode.ilike(f"%{q}%"),
            )
        )
    if category:
        query = query.join(Category).where(Category.name == category)

    result = await db.execute(query.order_by(Product.name))
    products = result.scalars().all()

    # Load category relationships
    for p in products:
        if p.category_id:
            cat = await db.get(Category, p.category_id)
            p.category_rel = cat

    out = [_to_response(p) for p in products]

    # Filter by stock status after computing
    if stock_status:
        out = [p for p in out if p.stock_status == stock_status]
    return out


# ── Barcode Lookup (used by scanner) ─────────────────────────────────────────
@router.get("/barcode/{barcode}", response_model=ProductResponse)
async def get_by_barcode(
    barcode: str,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    """Look up a product by barcode — called automatically when scanner fires."""
    result = await db.execute(
        select(Product).where(Product.barcode == barcode, Product.is_active == True)
    )
    p = result.scalar_one_or_none()
    if not p:
        raise HTTPException(status_code=404, detail=f"No product with barcode {barcode}")
    if p.category_id:
        p.category_rel = await db.get(Category, p.category_id)
    return _to_response(p)


# ── Get Single ────────────────────────────────────────────────────────────────
@router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: str,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    p = await db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    if p.category_id:
        p.category_rel = await db.get(Category, p.category_id)
    return _to_response(p)


# ── Create ────────────────────────────────────────────────────────────────────
@router.post("", response_model=ProductResponse, status_code=201)
async def create_product(
    data: ProductCreate,
    db: AsyncSession = Depends(get_db),
    staff: Staff = Depends(get_current_staff),
):
    """Add a new product to inventory. Any staff can add products."""
    existing = await db.execute(select(Product).where(Product.barcode == data.barcode))
    if existing.scalar_one_or_none():
        raise HTTPException(409, f"Barcode '{data.barcode}' already exists")

    p = Product(
        name=data.name, barcode=data.barcode, price=data.price,
        stock=data.stock, low_stock_threshold=data.low_stock_threshold,
        category_id=data.category_id, emoji=data.emoji,
    )
    db.add(p)
    await db.flush()

    # Log initial stock
    if data.stock > 0:
        db.add(StockMovement(
            product_id=p.id, staff_id=staff.id,
            movement_type="restock",
            quantity_change=data.stock,
            quantity_before=0, quantity_after=data.stock,
            notes="Initial stock on product creation",
        ))

    if data.category_id:
        p.category_rel = await db.get(Category, data.category_id)

    return _to_response(p)


# ── Update ────────────────────────────────────────────────────────────────────
@router.patch("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: str,
    data: ProductUpdate,
    db: AsyncSession = Depends(get_db),
    staff: Staff = Depends(require_manager),
):
    """Update product details. Requires manager or admin."""
    p = await db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")

    for field, value in data.model_dump(exclude_none=True).items():
        setattr(p, field, value)

    if p.category_id:
        p.category_rel = await db.get(Category, p.category_id)
    return _to_response(p)


# ── Stock Adjustment ──────────────────────────────────────────────────────────
@router.post("/{product_id}/stock", response_model=ProductResponse)
async def adjust_stock(
    product_id: str,
    data: StockAdjustment,
    db: AsyncSession = Depends(get_db),
    staff: Staff = Depends(get_current_staff),
):
    """
    Manually adjust stock (restock delivery, inventory count correction).
    Positive quantity = adding stock. Negative = removing.
    """
    p = await db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")

    new_stock = p.stock + data.quantity
    if new_stock < 0:
        raise HTTPException(400, f"Adjustment would result in negative stock ({new_stock})")

    db.add(StockMovement(
        product_id=p.id, staff_id=staff.id,
        movement_type="adjustment",
        quantity_change=data.quantity,
        quantity_before=p.stock, quantity_after=new_stock,
        notes=data.notes,
    ))
    p.stock = new_stock

    if p.category_id:
        p.category_rel = await db.get(Category, p.category_id)
    return _to_response(p)


# ── Delete (soft) ─────────────────────────────────────────────────────────────
@router.delete("/{product_id}", response_model=MessageOut)
async def delete_product(
    product_id: str,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(require_manager),
):
    """Soft-delete a product (sets is_active=False). Manager required."""
    p = await db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    p.is_active = False
    return {"message": f"Product '{p.name}' deactivated"}


# ── Stock Movement History ─────────────────────────────────────────────────────
@router.get("/{product_id}/movements")
async def get_stock_movements(
    product_id: str,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(get_current_staff),
):
    result = await db.execute(
        select(StockMovement)
        .where(StockMovement.product_id == product_id)
        .order_by(StockMovement.created_at.desc())
        .limit(limit)
    )
    movements = result.scalars().all()
    return [
        {
            "id": m.id, "type": m.movement_type,
            "change": m.quantity_change,
            "before": m.quantity_before, "after": m.quantity_after,
            "notes": m.notes, "created_at": m.created_at,
        }
        for m in movements
    ]


# ══════════════════════════════════════════════════════════
# CATEGORIES
# ══════════════════════════════════════════════════════════
cat_router = APIRouter(prefix="/api/categories", tags=["Categories"])


@cat_router.get("", response_model=list[CategoryResponse])
async def list_categories(db: AsyncSession = Depends(get_db), _: Staff = Depends(get_current_staff)):
    result = await db.execute(select(Category).order_by(Category.name))
    return result.scalars().all()


@cat_router.post("", response_model=CategoryResponse, status_code=201)
async def create_category(
    data: CategoryCreate,
    db: AsyncSession = Depends(get_db),
    _: Staff = Depends(require_manager),
):
    existing = await db.execute(select(Category).where(Category.name == data.name))
    if existing.scalar_one_or_none():
        raise HTTPException(409, "Category already exists")
    cat = Category(name=data.name)
    db.add(cat)
    await db.flush()
    return cat
