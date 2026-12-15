import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import List
import shutil
import bcrypt
from database import Base, engine
from jose import jwt
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Depends, HTTPException, status, Form, File, UploadFile
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session, selectinload

import models, schemas
from database import engine
from pydantic import BaseModel

# Auth & DB Dependencies
from deps import get_db, get_current_user, verify_admin, SECRET_KEY, ALGORITHM

# Email helper for password reset
from email_utils import send_password_reset_email

# Cloudinary (permanent image storage)
import cloudinary
import cloudinary.uploader

# Do tareeqe support hain:
#  1) Sirf ek variable CLOUDINARY_URL (cloudinary://API_KEY:API_SECRET@CLOUD_NAME), jo
#     Cloudinary dashboard se ek click mein copy hota hai (SDK isay khud padh leta hai), ya
#  2) Teen alag variables: CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET
CLOUDINARY_URL_SET = bool(os.getenv("CLOUDINARY_URL", "").strip())
CLOUDINARY_KEYS_SET = all(
    (os.getenv(k) or "").strip()
    for k in ("CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET")
)
CLOUDINARY_ENABLED = CLOUDINARY_URL_SET or CLOUDINARY_KEYS_SET

if CLOUDINARY_KEYS_SET and not CLOUDINARY_URL_SET:
    cloudinary.config(
        cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME").strip(),
        api_key=os.getenv("CLOUDINARY_API_KEY").strip(),
        api_secret=os.getenv("CLOUDINARY_API_SECRET").strip(),
        secure=True,
    )

# Cloud name secret nahi hota; debugging ke liye log mein dikhate hain (repr se space/case bhi dikhta hai)
print(f"[cloudinary] enabled={CLOUDINARY_ENABLED}, cloud_name={cloudinary.config().cloud_name!r}")

# LangGraph Qurandazi Router Import
from api.qurandazi import router as qurandazi_router
from api.chat import router as chat_router


ALLOWED_CATEGORIES = ["Washing Powders", "Cleaners", "Raw Chemicals", "Other"]


# Lifespan Context Manager
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Safe Database Init
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as e:
        print(f"Database table creation skipped on Vercel: {e}")

    # 1b. Purane products table mein category column nahi hota (create_all naye column nahi jodta)
    try:
        from sqlalchemy import text
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE products ADD COLUMN IF NOT EXISTS category VARCHAR DEFAULT 'Other'"))
    except Exception as e:
        print(f"Category column migration skipped: {e}")

    # 1c. tokens table mein physical-token ki details ke columns
    try:
        from sqlalchemy import text
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE tokens ADD COLUMN IF NOT EXISTS customer_name VARCHAR"))
            conn.execute(text("ALTER TABLE tokens ADD COLUMN IF NOT EXISTS phone_number VARCHAR"))
    except Exception as e:
        print(f"Token columns migration skipped: {e}")

    # 2. Safe Directory Creation
    try:
        upload_path = "/tmp/static/products" if os.environ.get("VERCEL") else "static/products"
        os.makedirs(upload_path, exist_ok=True)
    except Exception as e:
        print(f"Folder creation skipped: {e}")

    yield


# App Initialization with Lifespan
app = FastAPI(title="BM Chemical Platform API", lifespan=lifespan)

# FIXED: CORS Middleware MUST be added BEFORE options handlers
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,  # Wildcard (*) ke sath False hona zaroori hai
    allow_methods=["*"],
    allow_headers=["*"],
)

# Explicit Options Handler for Vercel Preflight Requests
@app.options("/{full_path:path}")
async def options_handler(full_path: str):
    return {"status": "ok"}

# Qurandazi Router
app.include_router(qurandazi_router)
app.include_router(chat_router)

# Static Files Serving setup
upload_dir = "/tmp/static" if os.environ.get("VERCEL") else "static"
if os.path.exists(upload_dir):
    app.mount("/static", StaticFiles(directory=upload_dir), name="static")

# Security Settings
ACCESS_TOKEN_EXPIRE_MINUTES = 30
PASSWORD_RESET_EXPIRE_MINUTES = 30

# Password Helpers
def get_password_hash(password: str) -> str:
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(pwd_bytes, salt)
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    password_bytes = plain_password.encode('utf-8')
    hashed_bytes = hashed_password.encode('utf-8')
    return bcrypt.checkpw(password_bytes, hashed_bytes)

# Root Endpoint
@app.get("/")
def read_root():
    return {"message": "Server is running successfully on Vercel!"}


# === 1. PRODUCT ENDPOINTS ===

@app.post("/products/", response_model=schemas.ProductResponse, status_code=status.HTTP_201_CREATED)
async def create_product(
    name: str = Form(...),
    description: str = Form(None),
    price: float = Form(...),
    stock: int = Form(...),
    category: str = Form("Other"),
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(verify_admin)
):
    category = (category or "Other").strip()
    if category not in ALLOWED_CATEGORIES:
        raise HTTPException(status_code=400, detail=f"Category in mein se ek honi chahiye: {', '.join(ALLOWED_CATEGORIES)}")

    if not (image.content_type or "").startswith("image/"):
        raise HTTPException(status_code=400, detail="Sirf image file upload karein (jpg, png, webp).")

    if CLOUDINARY_ENABLED:
        # Permanent storage: Cloudinary par upload, DB mein sirf secure URL save hota hai
        try:
            upload = await run_in_threadpool(
                cloudinary.uploader.upload,
                image.file,
                folder="bm-chemicals/products",
                resource_type="image",
            )
            image_url_path = upload["secure_url"]
        except Exception as e:
            print(f"[create_product] Cloudinary upload failed: {e} (cloud_name used: {cloudinary.config().cloud_name!r})")
            raise HTTPException(status_code=502, detail="Image upload failed. Please try again.")
    else:
        # Fallback (Cloudinary set nahi): local/tmp folder, jo serverless par permanent nahi hota
        UPLOAD_DIR = "/tmp/static/products" if os.environ.get("VERCEL") else "static/products"
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        file_path = os.path.join(UPLOAD_DIR, image.filename)

        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(image.file, buffer)

        image_url_path = f"/{file_path}".replace("\\", "/")

    db_product = models.Product(
        name=name,
        description=description,
        price=price,
        stock=stock,
        category=category,
        image_url=image_url_path
    )

    db.add(db_product)
    db.commit()
    db.refresh(db_product)
    return db_product

@app.get("/products/", response_model=List[schemas.ProductResponse])
def get_products(db: Session = Depends(get_db)):
    return db.query(models.Product).all()

@app.put("/products/{product_id}", response_model=schemas.ProductResponse)
def update_product(
    product_id: int,
    updated_product: schemas.ProductCreate,
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(verify_admin)
):
    db_product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if db_product is None:
        raise HTTPException(status_code=404, detail="Product not found!")

    db_product.name = updated_product.name
    db_product.description = updated_product.description
    db_product.price = updated_product.price
    db_product.stock = updated_product.stock
    if updated_product.category:
        if updated_product.category not in ALLOWED_CATEGORIES:
            raise HTTPException(status_code=400, detail="Invalid category")
        db_product.category = updated_product.category

    db.commit()
    db.refresh(db_product)
    return db_product

@app.delete("/products/{product_id}")
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(verify_admin)
):
    db_product = db.query(models.Product).filter(models.Product.id == product_id).first()
    if db_product is None:
        raise HTTPException(status_code=404, detail="Product not found!")

    db.delete(db_product)
    db.commit()
    return {"message": f"Product with ID {product_id} has been deleted successfully!"}


# === 2. SECURITY & AUTH ENDPOINTS ===

@app.post("/register", response_model=schemas.UserResponse)
def register_user(user: schemas.UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(models.User).filter(models.User.email == user.email).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Email already registered!")

    hashed_pwd = get_password_hash(user.password)

    # SECURITY: public signup can NEVER create an admin account,
    # regardless of what role value is sent in the request body.
    new_user = models.User(email=user.email, hashed_password=hashed_pwd, role="customer")
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user

@app.post("/login", response_model=schemas.Token)
def login(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == form_data.username).first()

    if not user or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode = {"sub": user.email, "exp": expire}
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

    return {"access_token": encoded_jwt, "token_type": "bearer", "role": user.role}


# === 2b. FORGOT / RESET PASSWORD ===

@app.post("/forgot-password", response_model=schemas.MessageResponse)
def forgot_password(data: schemas.ForgotPasswordRequest, db: Session = Depends(get_db)):
    generic_response = {"message": "If that email is registered, a reset link has been sent."}

    print(f"[forgot-password] Lookup requested for email: {data.email}")
    user = db.query(models.User).filter(models.User.email == data.email).first()
    if not user:
        print(f"[forgot-password] No user found in DB for email: {data.email}")
        # Don't reveal whether the email exists or not
        return generic_response
    print(f"[forgot-password] User found: id={user.id}, email={user.email}")

    reset_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(minutes=PASSWORD_RESET_EXPIRE_MINUTES)

    token_entry = models.PasswordResetToken(
        user_id=user.id,
        token=reset_token,
        expires_at=expires_at,
        used=False,
    )
    db.add(token_entry)
    db.commit()

    send_password_reset_email(user.email, reset_token)

    return generic_response

@app.post("/reset-password", response_model=schemas.MessageResponse)
def reset_password(data: schemas.ResetPasswordRequest, db: Session = Depends(get_db)):
    token_entry = db.query(models.PasswordResetToken).filter(
        models.PasswordResetToken.token == data.token
    ).first()

    if not token_entry or token_entry.used:
        raise HTTPException(status_code=400, detail="Invalid or already used reset link.")

    expires_at = token_entry.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if expires_at < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Reset link has expired. Please request a new one.")

    user = db.query(models.User).filter(models.User.id == token_entry.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    user.hashed_password = get_password_hash(data.new_password)
    token_entry.used = True
    db.commit()

    return {"message": "Password has been reset successfully. You can now log in."}


# === 3. ORDERS ENDPOINTS ===

def _load_order(db: Session, order_id: int) -> models.Order:
    """Order ko items aur product ke naam ke saath load karta hai (response ke liye)."""
    return (
        db.query(models.Order)
        .options(selectinload(models.Order.items).selectinload(models.OrderItem.product))
        .filter(models.Order.id == order_id)
        .one()
    )


def _place_order(db: Session, user: models.User, requested: list) -> models.Order:
    """Ek hi transaction mein: stock check, order + items, stock minus, aur 1 lucky-draw token."""
    merged = {}
    for pid, qty in requested:  # ek hi product do baar ho to quantity jod do
        merged[pid] = merged.get(pid, 0) + qty
    if not merged:
        raise HTTPException(status_code=400, detail="Cart khali hai.")

    # row lock: do log ek hi waqt mein aakhri stock na khareed saken
    products = (
        db.query(models.Product)
        .filter(models.Product.id.in_(list(merged)))
        .order_by(models.Product.id)
        .with_for_update()
        .all()
    )
    by_id = {p.id: p for p in products}

    for pid, qty in merged.items():
        product = by_id.get(pid)
        if not product:
            raise HTTPException(status_code=404, detail="Cart ka ek product ab maujood nahi hai.")
        if (product.stock or 0) < qty:
            raise HTTPException(
                status_code=400,
                detail=f"Stock kam hai! '{product.name}' ke sirf {product.stock or 0} items available hain.",
            )

    total = sum(by_id[pid].price * qty for pid, qty in merged.items())
    first_pid = next(iter(merged))
    order = models.Order(
        user_id=user.id,
        product_id=first_pid,                # purani screens ke liye (pehla product)
        quantity=sum(merged.values()),       # kul quantity
        total_price=total,
        status="pending",
    )
    db.add(order)
    db.flush()

    for pid, qty in merged.items():
        db.add(models.OrderItem(order_id=order.id, product_id=pid, quantity=qty, unit_price=by_id[pid].price))
        by_id[pid].stock -= qty

    db.add(models.Token(
        token_code=f"BM-ONLINE-{uuid.uuid4().hex[:8].upper()}",
        token_type="ONLINE",
        user_id=user.id,
        order_id=order.id,
        is_claimed=True,
    ))
    db.commit()
    return _load_order(db, order.id)


def _restore_stock(db: Session, order: models.Order) -> None:
    """Order cancel hone par stock wapas (cart orders mein har item ka)."""
    if order.items:
        for item in order.items:
            product = db.query(models.Product).filter(models.Product.id == item.product_id).first()
            if product:
                product.stock += item.quantity
    else:  # purane single-product orders
        product = db.query(models.Product).filter(models.Product.id == order.product_id).first()
        if product:
            product.stock += order.quantity


@app.post("/orders/", response_model=schemas.OrderResponse, status_code=status.HTTP_201_CREATED)
def place_order(
    order_data: schemas.OrderCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    if order_data.quantity < 1:
        raise HTTPException(status_code=400, detail="Quantity kam az kam 1 honi chahiye.")
    return _place_order(db, current_user, [(order_data.product_id, order_data.quantity)])


@app.post("/orders/checkout", response_model=schemas.OrderResponse, status_code=status.HTTP_201_CREATED)
def checkout_cart(
    data: schemas.CartCheckout,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    return _place_order(db, current_user, [(i.product_id, i.quantity) for i in data.items])


@app.get("/orders/my-orders", response_model=List[schemas.OrderResponse])
def get_my_orders(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    return (
        db.query(models.Order)
        .options(selectinload(models.Order.items).selectinload(models.OrderItem.product))
        .filter(models.Order.user_id == current_user.id)
        .order_by(models.Order.id.desc())
        .all()
    )


@app.get("/orders/all", response_model=List[schemas.OrderResponse])
def get_all_orders(
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(verify_admin)
):
    return (
        db.query(models.Order)
        .options(selectinload(models.Order.items).selectinload(models.OrderItem.product))
        .order_by(models.Order.id.desc())
        .all()
    )

@app.patch("/orders/{order_id}/status", response_model=schemas.OrderResponse)
def update_order_status_patch(
    order_id: int,
    status_data: dict,
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(verify_admin)
):
    db_order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not db_order:
        raise HTTPException(status_code=404, detail="Order nahi mila!")

    status_update = status_data.get("status", "").lower()
    valid_statuses = ["pending", "approved", "shipped", "delivered", "cancelled"]
    if status_update not in valid_statuses:
        raise HTTPException(status_code=400, detail="Invalid status!")

    if status_update == "cancelled" and db_order.status != "cancelled":
        _restore_stock(db, db_order)

    db_order.status = status_update
    db.commit()
    return _load_order(db, db_order.id)

@app.put("/orders/{order_id}", response_model=schemas.OrderResponse)
def update_order_status(
    order_id: int,
    status_update: str = Form(...),
    db: Session = Depends(get_db),
    current_admin: models.User = Depends(verify_admin)
):
    db_order = db.query(models.Order).filter(models.Order.id == order_id).first()
    if not db_order:
        raise HTTPException(status_code=404, detail="Order nahi mila!")

    status_update = status_update.lower()
    valid_statuses = ["pending", "approved", "shipped", "delivered", "cancelled"]
    if status_update not in valid_statuses:
        raise HTTPException(status_code=400, detail="Invalid status!")

    if status_update == "cancelled" and db_order.status != "cancelled":
        _restore_stock(db, db_order)

    db_order.status = status_update
    db.commit()
    return _load_order(db, db_order.id)


# === 4. TOKEN ENDPOINTS ===

class TokenSubmitRequest(BaseModel):
    token_code: str
    customer_name: str
    phone_number: str

@app.post("/tokens/submit")
def submit_physical_token(data: TokenSubmitRequest, db: Session = Depends(get_db)):
    """Market packet ka token claim karna: code pehle se admin ne generate kiya hua hona chahiye."""
    code = (data.token_code or "").strip().upper()
    name = (data.customer_name or "").strip()
    phone = re.sub(r"[\s-]", "", data.phone_number or "")

    if not code or not name:
        raise HTTPException(status_code=400, detail="Token code aur naam zaroori hain.")
    if not re.fullmatch(r"\+?\d{10,15}", phone):
        raise HTTPException(status_code=400, detail="Sahi phone number likhein (jaise 03001234567).")

    # with_for_update: do log ek hi waqt mein ek code claim na kar saken
    token = (
        db.query(models.Token)
        .filter(models.Token.token_code == code)
        .with_for_update()
        .first()
    )
    if token is None:
        raise HTTPException(status_code=404, detail="Ye token code galat hai. Packet par likha code dobara check karein.")
    if token.token_type != "PHYSICAL":
        raise HTTPException(status_code=400, detail="Ye code online order ka hai, market packet ka nahi.")
    if token.is_claimed:
        raise HTTPException(status_code=400, detail="Ye token pehle hi use ho chuka hai.")

    token.is_claimed = True
    token.customer_name = name
    token.phone_number = phone
    db.commit()

    return {"message": "Token registered successfully for Lucky Draw!", "token_code": token.token_code}

@app.get("/tokens/my-tokens")
def get_my_tokens(
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user)
):
    tokens = db.query(models.Token).filter(models.Token.user_id == current_user.id).all()
    return {
        "success": True,
        "total_tokens": len(tokens),
        "tokens": [
            {
                "id": t.id,
                "token_code": t.token_code,
                "token_type": t.token_type,
                "order_id": t.order_id,
                "created_at": t.created_at
            }
            for t in tokens
        ]
    }