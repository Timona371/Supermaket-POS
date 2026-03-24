"""
All POS database models.
"""
import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    String, Boolean, Integer, Float, DateTime,
    ForeignKey, Text, UniqueConstraint, Numeric
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import ARRAY
from app.core.database import Base


def utcnow():
    return datetime.now(timezone.utc)


# ── Staff / Users ─────────────────────────────────────────────────────────────
class Staff(Base):
    __tablename__ = "staff"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="cashier")  # cashier / manager / admin
    pin: Mapped[str | None] = mapped_column(String(10), nullable=True)  # 4-digit PIN for quick login
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    transactions: Mapped[list["Transaction"]] = relationship("Transaction", back_populates="cashier")


# ── Category ──────────────────────────────────────────────────────────────────
class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    products: Mapped[list["Product"]] = relationship("Product", back_populates="category_rel")


# ── Product ───────────────────────────────────────────────────────────────────
class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    barcode: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    price: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, default=0)
    low_stock_threshold: Mapped[int] = mapped_column(Integer, default=5)
    category_id: Mapped[str | None] = mapped_column(String, ForeignKey("categories.id"), nullable=True)
    emoji: Mapped[str] = mapped_column(String(10), default="🛒")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    category_rel: Mapped["Category"] = relationship("Category", back_populates="products")
    transaction_items: Mapped[list["TransactionItem"]] = relationship("TransactionItem", back_populates="product")


# ── Customer / Loyalty ────────────────────────────────────────────────────────
class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    phone: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    loyalty_points: Mapped[int] = mapped_column(Integer, default=0)
    tier: Mapped[str] = mapped_column(String(20), default="bronze")  # bronze/silver/gold
    total_visits: Mapped[int] = mapped_column(Integer, default=0)
    total_spent: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    transactions: Mapped[list["Transaction"]] = relationship("Transaction", back_populates="customer")


# ── Transaction ───────────────────────────────────────────────────────────────
class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    txn_number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)  # TXN-0001
    cashier_id: Mapped[str] = mapped_column(String, ForeignKey("staff.id"), nullable=False)
    customer_id: Mapped[str | None] = mapped_column(String, ForeignKey("customers.id"), nullable=True)

    subtotal: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    tax_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)
    discount_amount: Mapped[float] = mapped_column(Numeric(10, 2), default=0)
    total_amount: Mapped[float] = mapped_column(Numeric(10, 2), nullable=False)

    payment_method: Mapped[str] = mapped_column(String(50), nullable=False)  # cash/card/mpesa
    amount_tendered: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)
    change_given: Mapped[float | None] = mapped_column(Numeric(10, 2), nullable=True)

    status: Mapped[str] = mapped_column(String(20), default="completed")  # completed/voided/refunded
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    cashier: Mapped["Staff"] = relationship("Staff", back_populates="transactions")
    customer: Mapped["Customer"] = relationship("Customer", back_populates="transactions")
    items: Mapped[list["TransactionItem"]] = relationship("TransactionItem", back_populates="transaction")


# ── Transaction Item ──────────────────────────────────────────────────────────
class TransactionItem(Base):
    __tablename__ = "transaction_items"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    transaction_id: Mapped[str] = mapped_column(String, ForeignKey("transactions.id", ondelete="CASCADE"))
    product_id: Mapped[str] = mapped_column(String, ForeignKey("products.id"))
    product_name: Mapped[str] = mapped_column(String(200))  # snapshot at time of sale
    product_barcode: Mapped[str] = mapped_column(String(100))
    unit_price: Mapped[float] = mapped_column(Numeric(10, 2))
    quantity: Mapped[int] = mapped_column(Integer)
    line_total: Mapped[float] = mapped_column(Numeric(10, 2))

    transaction: Mapped["Transaction"] = relationship("Transaction", back_populates="items")
    product: Mapped["Product"] = relationship("Product", back_populates="transaction_items")


# ── Stock Movement Log ────────────────────────────────────────────────────────
class StockMovement(Base):
    __tablename__ = "stock_movements"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    product_id: Mapped[str] = mapped_column(String, ForeignKey("products.id"))
    staff_id: Mapped[str | None] = mapped_column(String, ForeignKey("staff.id"), nullable=True)
    movement_type: Mapped[str] = mapped_column(String(30))  # sale / restock / adjustment / void
    quantity_change: Mapped[int] = mapped_column(Integer)   # negative = reduction
    quantity_before: Mapped[int] = mapped_column(Integer)
    quantity_after: Mapped[int] = mapped_column(Integer)
    reference_id: Mapped[str | None] = mapped_column(String, nullable=True)  # transaction id
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
