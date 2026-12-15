from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, DateTime, Text
from sqlalchemy.orm import relationship
from database import Base


# === 1. QURANDAZI MODEL ===
class QurandaziEntry(Base):
    __tablename__ = "qurandazi_entries"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.now)  # 👈 Fixed syntax (. hataya)


# === 2. PRODUCT MODEL ===
class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True, nullable=False)
    description = Column(String)
    price = Column(Float, nullable=False)
    stock = Column(Integer, default=0)
    image_url = Column(String, nullable=True)
    category = Column(String, default="Other", server_default="Other")


# === 3. USER MODEL ===
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    is_active = Column(Boolean, default=True)
    role = Column(String, default="customer")


# === 4. ORDER MODEL ===
class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    quantity = Column(Integer, default=1)
    total_price = Column(Float)
    status = Column(String, default="pending")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relationship to Token (ek order = ek lucky-draw token)
    token = relationship("Token", back_populates="order", uselist=False)
    # Cart orders mein kai products hote hain
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, default=1)
    unit_price = Column(Float)  # order ke waqt ki price (baad mein price badle to purana order na badle)

    order = relationship("Order", back_populates="items")
    product = relationship("Product")

    @property
    def product_name(self):
        return self.product.name if self.product else None


class Token(Base):
    __tablename__ = "tokens"

    id = Column(Integer, primary_key=True, index=True)
    token_code = Column(String, unique=True, index=True)
    token_type = Column(String, default="ONLINE")  # "ONLINE" or "PHYSICAL"
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=True)
    is_claimed = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    # Physical (market packet) tokens ke liye: claim karne wale ki details
    customer_name = Column(String, nullable=True)
    phone_number = Column(String, nullable=True)

    order = relationship("Order", back_populates="token")


# === 5. PASSWORD RESET TOKEN MODEL ===
class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    token = Column(String, unique=True, index=True, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# === 6. QURANDAZI DRAW MODEL ===
class Draw(Base):
    __tablename__ = "draws"

    id = Column(Integer, primary_key=True, index=True)
    # PENDING_ADMIN_APPROVAL -> WINNER_ANNOUNCED ya DRAW_REJECTED_BY_ADMIN
    status = Column(String, default="PENDING_ADMIN_APPROVAL", index=True)
    candidate_token = Column(String, nullable=False)
    pool_size = Column(Integer, default=0)
    pool_snapshot = Column(Text, nullable=True)  # draw ke waqt eligible tokens ki JSON list (audit ke liye)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    decided_at = Column(DateTime, nullable=True)
    decided_by = Column(String, nullable=True)


# === 7. CHAT RATE-LIMIT LOG ===
class ChatLog(Base):
    __tablename__ = "chat_logs"

    id = Column(Integer, primary_key=True, index=True)
    ip = Column(String, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc).replace(tzinfo=None), index=True)