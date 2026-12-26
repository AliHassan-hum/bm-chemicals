# bm-chemical-backend/rate_limiter.py
# Per-IP rate limit jo PostgreSQL mein gina jata hai (chat limiter ki tarah),
# kyunke Vercel par memory requests ke beech nahi bachti. Koi naya package nahi chahiye.
import random
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy import Column, DateTime, Integer, String, func
from sqlalchemy.orm import Session

from database import Base, engine


class RateLimitLog(Base):
    __tablename__ = "rate_limit_logs"

    id = Column(Integer, primary_key=True, index=True)
    bucket = Column(String(50), index=True, nullable=False)
    ip = Column(String(64), index=True, nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        index=True,
        nullable=False,
    )


_table_ready = False


def _ensure_table():
    """Table pehli dafa khud ban jati hai (migration ki zaroorat nahi)."""
    global _table_ready
    if not _table_ready:
        RateLimitLog.__table__.create(bind=engine, checkfirst=True)
        _table_ready = True


def client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def rate_limit(db: Session, request: Request, bucket: str, limit: int, window_seconds: int) -> None:
    """Is IP ne `window_seconds` mein `limit` se zyada requests ki to 429 deta hai.
    Agar limiter khud kharab ho (DB error), to request rokte nahi (fail-open)."""
    blocked = False
    try:
        _ensure_table()
        ip = client_ip(request)
        now = datetime.now(timezone.utc)
        since = now - timedelta(seconds=window_seconds)

        count = (
            db.query(func.count(RateLimitLog.id))
            .filter(
                RateLimitLog.bucket == bucket,
                RateLimitLog.ip == ip,
                RateLimitLog.created_at >= since,
            )
            .scalar()
            or 0
        )
        if count >= limit:
            blocked = True
        else:
            db.add(RateLimitLog(bucket=bucket, ip=ip, created_at=now))
            if random.random() < 0.02:  # purane records kabhi kabhi saaf
                db.query(RateLimitLog).filter(
                    RateLimitLog.created_at < now - timedelta(days=1)
                ).delete(synchronize_session=False)
            db.commit()
    except Exception as e:
        db.rollback()
        print(f"[rate_limit] limiter error ({bucket}): {type(e).__name__}")
        return

    if blocked:
        raise HTTPException(
            status_code=429,
            detail="Bohat zyada requests. Thori der baad dobara try karein.",
        )
