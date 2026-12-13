from sqlalchemy import (
    Column, Integer, String, Float, DateTime, Date,
    ForeignKey, Boolean, Text, UniqueConstraint
)
from sqlalchemy.orm import relationship
from .database import Base
from datetime import datetime


# ── Product ────────────────────────────────────────────────────────────────
class Product(Base):

    __tablename__ = "products"

    id            = Column(Integer, primary_key=True, index=True)
    name          = Column(String, nullable=False, index=True)
    sku           = Column(String, unique=True, nullable=False, index=True)
    category      = Column(String, nullable=False, index=True)
    description   = Column(Text, nullable=True)

    stock         = Column(Integer, default=0, nullable=False)
    price         = Column(Float, nullable=False)
    cost_price    = Column(Float, nullable=True)       # for profit margin calc
    reorder_point = Column(Integer, default=10)        # low stock threshold
    reorder_qty   = Column(Integer, default=50)        # how much to reorder

    supplier_id   = Column(Integer, ForeignKey("suppliers.id"), nullable=True)

    is_active     = Column(Boolean, default=True)
    created_at    = Column(DateTime, default=datetime.utcnow)
    updated_at    = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # relationships
    supplier      = relationship("Supplier", back_populates="products")
    orders        = relationship("Order", back_populates="product")
    stock_history = relationship("StockHistory", back_populates="product")


# ── StockHistory ───────────────────────────────────────────────────────────
class StockHistory(Base):

    __tablename__ = "stock_history"

    id            = Column(Integer, primary_key=True, index=True)
    product_id    = Column(Integer, ForeignKey("products.id"), nullable=False)

    change        = Column(Integer, nullable=False)   # +ve = added, -ve = removed
    stock_before  = Column(Integer, nullable=True)    # snapshot before change
    stock_after   = Column(Integer, nullable=True)    # snapshot after change

    # action: "sale" | "restock" | "adjustment" | "return" | "damage"
    action        = Column(String, nullable=False)
    note          = Column(Text, nullable=True)

    created_at    = Column(DateTime, default=datetime.utcnow, index=True)

    # relationships
    product       = relationship("Product", back_populates="stock_history")


# ── Order ──────────────────────────────────────────────────────────────────
class Order(Base):

    __tablename__ = "orders"

    id            = Column(Integer, primary_key=True, index=True)
    product_id    = Column(Integer, ForeignKey("products.id"), nullable=False)

    quantity      = Column(Integer, nullable=False)
    unit_price    = Column(Float, nullable=True)      # price at time of order
    total_price   = Column(Float, nullable=True)      # quantity × unit_price

    # status: "pending" | "confirmed" | "shipped" | "delivered" | "cancelled"
    status        = Column(String, default="pending")
    note          = Column(Text, nullable=True)

    created_at    = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at    = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # relationships
    product       = relationship("Product", back_populates="orders")


# ── Supplier ───────────────────────────────────────────────────────────────
class Supplier(Base):

    __tablename__ = "suppliers"

    id            = Column(Integer, primary_key=True, index=True)
    name          = Column(String, nullable=False)
    phone         = Column(String, nullable=True)
    email         = Column(String, nullable=True)
    address       = Column(Text, nullable=True)

    lead_time_days= Column(Integer, default=7)        # avg delivery days
    is_active     = Column(Boolean, default=True)

    created_at    = Column(DateTime, default=datetime.utcnow)

    # relationships
    products      = relationship("Product", back_populates="supplier")


# ── User ───────────────────────────────────────────────────────────────────
class User(Base):

    __tablename__ = "users"

    id            = Column(Integer, primary_key=True, index=True)
    email         = Column(String, unique=True, nullable=False, index=True)
    password      = Column(String, nullable=False)    # store hashed, never plain

    # role: "admin" | "manager" | "viewer"
    role          = Column(String, default="viewer")
    is_active     = Column(Boolean, default=True)

    # False only for self sign-ups that haven't entered their email code yet
    email_verified = Column(Boolean, default=True, nullable=False)

    created_at    = Column(DateTime, default=datetime.utcnow)
    last_login    = Column(DateTime, nullable=True)


# ── Email verification codes (self sign-up) ────────────────────────────────
class EmailVerification(Base):

    __tablename__ = "email_verifications"

    id           = Column(Integer, primary_key=True)
    user_id      = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    code_hash    = Column(String, nullable=False)     # never store the code itself
    expires_at   = Column(DateTime, nullable=False)
    attempts     = Column(Integer, default=0, nullable=False)
    last_sent_at = Column(DateTime, nullable=False)

# ── Past sales imported for forecasting ───────────────────────────────────
# One row per product per month. Kept apart from orders so importing history
# never touches stock levels, revenue or the orders list.
class SalesHistory(Base):

    __tablename__ = "sales_history"
    __table_args__ = (UniqueConstraint("product_id", "month", name="uq_sales_history_product_month"),)

    id         = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    month      = Column(Date, nullable=False)          # first day of the month
    quantity   = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
