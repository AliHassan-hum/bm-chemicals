import os
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

import models
from database import SessionLocal

# Security Configurations
# SECRET_KEY code mein nahi, environment variable mein rehti hai (GitHub par leak na ho).
SECRET_KEY = (os.getenv("SECRET_KEY") or "").strip()
if not SECRET_KEY:
    if os.environ.get("VERCEL"):
        raise RuntimeError(
            "SECRET_KEY environment variable set nahi hai. "
            "Vercel > Settings > Environment Variables mein SECRET_KEY add karein."
        )
    SECRET_KEY = "dev-only-insecure-key"  # sirf local development ke liye
ALGORITHM = (os.getenv("ALGORITHM") or "HS256").strip()

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/login")

# Database Session Helper
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Token Verify Function
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
        
    user = db.query(models.User).filter(models.User.email == email).first()
    if user is None:
        raise credentials_exception
    return user

# Admin Verification
def verify_admin(current_user: models.User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Sirf Admin hi yeh kaam kar sakta hai!"
        )
    return current_user