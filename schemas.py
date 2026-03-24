from __future__ import annotations
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, field_validator


# ── Auth ──────────────────────────────────────────────────────────────────────
class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class PinLoginRequest(BaseModel):
    pin: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    staff: "StaffResponse"


# ── Staff ─────────────────────────────────────────────────────────────────────
class StaffCreate(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str = "cashier"
    pin: Optional[str] = None

    @field_validator("role")
    @classmethod
    def valid_role(cls, v):
        if v not in ("cashier", "manager", "admin"):
            raise ValueError("Role must be cashier, manager, or admin")
        return v

    @field_validator("pin")
    @classmethod
    def valid_pin(cls, v):
        if v and (not v.isdigit() or len(v) != 4):
            raise ValueError("PIN must be exactly 4 digits")
        return v


class StaffUpdate(BaseModel):
    name: Optional[str] = None
    role: Optional[str] = None
    pin: Optional[str] = None
    is_active: Optional[bool] = None


class StaffResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str
    is_active: bool
    created_at: datetime
    last_login: Optional[datetime]
    model_config = {"from_attributes": True}


# ── Category ──────────────────────────────────────────────────────────────────
class CategoryCreate(BaseModel):
    name: str


class CategoryResponse(BaseModel):
    id: str
    name: str
    model_config = {"from_attributes": True}


# ── Product ───────────────────────────────────────────────────────────────────
class ProductCreate(BaseModel):
    name: str
    barcode: str
    price: float
    stock: int = 0
    low_stock_threshold: int = 5
    category_id: Optional[str] = None
    emoji: str = "🛒"

    @field_validator("price")
    @classmethod
    def positive_price(cls, v):
        if v <= 0:
            raise ValueError("Price must be greater than 0")
        return round(v, 2)

    @field_validator("stock")
    @classmethod
    def non_negative_stock(cls, v):
        if v < 0:
            raise ValueError("Stock cannot be negative")
        return v


class ProductUpdate(BaseModel):
    name: Optional[str] = None
    price: Optional[float] = None
    stock: Optional[int] = None
    low_stock_threshold: Optional[int] = None
    category_id: Optional[str] = None
    emoji: Optional[str] = None
    is_active: Optional[bool] = None


class StockAdjustment(BaseModel):
    quantity: int
    notes: Optional[str] = None


class ProductResponse(BaseModel):
    id: str
    name: str
    barcode: str
    price: float
    stock: int
    low_stock_threshold: int
    category_id: Optional[str]
    category: Optional[str] = None  # category name
    emoji: str
    is_active: bool
    stock_status: str = ""  # ok / low / out — computed
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Customer ──────────────────────────────────────────────────────────────────
class CustomerCreate(BaseModel):
    name: str
    phone: str
    email: Optional[str] = None

    @field_validator("phone")
    @classmethod
    def clean_phone(cls, v):
        cleaned = v.replace(" ", "").replace("-", "")
        if len(cleaned) < 9:
            raise ValueError("Invalid phone number")
        return cleaned


class CustomerUpdate(BaseModel):
    name: Optional[str] = None
    email: Optional[str] = None


class CustomerResponse(BaseModel):
    id: str
    name: str
    phone: str
    email: Optional[str]
    loyalty_points: int
    tier: str
    total_visits: int
    total_spent: float
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Cart / Checkout ───────────────────────────────────────────────────────────
class CartItem(BaseModel):
    product_id: str
    quantity: int

    @field_validator("quantity")
    @classmethod
    def positive_qty(cls, v):
        if v <= 0:
            raise ValueError("Quantity must be at least 1")
        return v


class CheckoutRequest(BaseModel):
    items: list[CartItem]
    payment_method: str
    customer_id: Optional[str] = None
    amount_tendered: Optional[float] = None
    notes: Optional[str] = None

    @field_validator("payment_method")
    @classmethod
    def valid_payment(cls, v):
        if v not in ("cash", "card", "mpesa"):
            raise ValueError("Payment method must be cash, card, or mpesa")
        return v

    @field_validator("items")
    @classmethod
    def non_empty(cls, v):
        if not v:
            raise ValueError("Cart cannot be empty")
        return v


class TransactionItemResponse(BaseModel):
    id: str
    product_id: str
    product_name: str
    product_barcode: str
    unit_price: float
    quantity: int
    line_total: float
    model_config = {"from_attributes": True}


class TransactionResponse(BaseModel):
    id: str
    txn_number: str
    cashier_id: str
    cashier_name: str = ""
    customer_id: Optional[str]
    customer_name: Optional[str] = None
    subtotal: float
    tax_amount: float
    discount_amount: float
    total_amount: float
    payment_method: str
    amount_tendered: Optional[float]
    change_given: Optional[float]
    status: str
    items: list[TransactionItemResponse] = []
    created_at: datetime
    model_config = {"from_attributes": True}


# ── Reports ───────────────────────────────────────────────────────────────────
class DailySummary(BaseModel):
    date: str
    total_revenue: float
    total_transactions: int
    avg_basket_size: float
    total_items_sold: int
    payment_breakdown: dict
    top_products: list[dict]
    low_stock_count: int
    out_of_stock_count: int


class SalesReport(BaseModel):
    period: str
    total_revenue: float
    total_transactions: int
    daily_breakdown: list[dict]


# ── Generic ───────────────────────────────────────────────────────────────────
class MessageOut(BaseModel):
    message: str


class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
    has_next: bool
