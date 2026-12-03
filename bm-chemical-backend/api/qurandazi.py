import json
import secrets
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import models
from auditor_agent import run_selection, run_decision
from deps import get_db, verify_admin

router = APIRouter(prefix="/qurandazi", tags=["Qurandazi Lucky Draw"])

# Aise letters nahi jo aapas mein confuse hote hain (0/O, 1/I)
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class GenerateRequest(BaseModel):
    count: int = Field(..., ge=1, le=200, example=50)


class DecisionRequest(BaseModel):
    draw_id: int = Field(..., example=1)
    approve: bool = Field(..., example=True)


# ---------- helpers ----------
def _won_tokens(db: Session) -> set:
    rows = db.query(models.Draw.candidate_token).filter(models.Draw.status == "WINNER_ANNOUNCED").all()
    return {r[0] for r in rows}


def build_pool(db: Session):
    """Eligible tokens: cancelled order ke baghair ONLINE + claim ho chuke PHYSICAL, jo pehle jeet na chuke hon."""
    won = _won_tokens(db)
    online_rows = (
        db.query(models.Token.token_code)
        .join(models.Order, models.Token.order_id == models.Order.id)
        .filter(models.Token.token_type == "ONLINE", models.Order.status != "cancelled")
        .all()
    )
    physical_rows = (
        db.query(models.Token.token_code)
        .filter(models.Token.token_type == "PHYSICAL", models.Token.is_claimed == True)  # noqa: E712
        .all()
    )
    online = [r[0] for r in online_rows if r[0] not in won]
    physical = [r[0] for r in physical_rows if r[0] not in won]
    return online, physical


def _owner_info(db: Session, token_code: str) -> dict:
    token = db.query(models.Token).filter(models.Token.token_code == token_code).first()
    if token is None:
        return {"token_code": token_code, "type": None}
    info = {"token_code": token.token_code, "type": token.token_type}
    if token.token_type == "PHYSICAL":
        info["name"] = token.customer_name
        info["phone"] = token.phone_number
    else:
        user = db.query(models.User).filter(models.User.id == token.user_id).first() if token.user_id else None
        info["email"] = user.email if user else None
        info["order_id"] = token.order_id
    return info


def _iso(dt: Optional[datetime]):
    return dt.isoformat() if dt else None


def _draw_dict(db: Session, draw: models.Draw) -> dict:
    return {
        "id": draw.id,
        "status": draw.status,
        "candidate_token": draw.candidate_token,
        "owner": _owner_info(db, draw.candidate_token),
        "pool_size": draw.pool_size,
        "created_at": _iso(draw.created_at),
        "decided_at": _iso(draw.decided_at),
        "decided_by": draw.decided_by,
    }


# ---------- endpoints (sab admin-only) ----------
@router.get("/pool")
def pool_summary(db: Session = Depends(get_db), admin: models.User = Depends(verify_admin)):
    online, physical = build_pool(db)
    unclaimed = (
        db.query(models.Token)
        .filter(models.Token.token_type == "PHYSICAL", models.Token.is_claimed == False)  # noqa: E712
        .count()
    )
    return {
        "online_tokens": len(online),
        "physical_tokens": len(physical),
        "physical_unclaimed": unclaimed,
        "previous_winners": len(_won_tokens(db)),
        "eligible_total": len(online) + len(physical),
    }


@router.post("/generate-tokens")
def generate_physical_tokens(
    data: GenerateRequest,
    db: Session = Depends(get_db),
    admin: models.User = Depends(verify_admin),
):
    """Market packets ke liye naye PHYSICAL token codes banata hai (customer inhe Token Entry page par claim karta hai)."""
    codes: List[str] = []
    while len(codes) < data.count:
        code = "BM-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if code in codes:
            continue
        if db.query(models.Token.id).filter(models.Token.token_code == code).first():
            continue
        codes.append(code)

    for code in codes:
        db.add(models.Token(token_code=code, token_type="PHYSICAL", is_claimed=False))
    db.commit()
    return {"success": True, "count": len(codes), "codes": codes}


@router.post("/start-draw")
def start_draw(db: Session = Depends(get_db), admin: models.User = Depends(verify_admin)):
    pending = db.query(models.Draw).filter(models.Draw.status == "PENDING_ADMIN_APPROVAL").first()
    if pending:
        raise HTTPException(
            status_code=409,
            detail="Ek draw pehle se approval ka intezar kar raha hai. Pehle us ka faisla karein.",
        )

    online, physical = build_pool(db)
    pool = online + physical
    result = run_selection(pool)
    if result.get("status") == "REJECTED":
        raise HTTPException(status_code=400, detail=result.get("rejection_reason", "Draw start nahi ho saka."))

    draw = models.Draw(
        status="PENDING_ADMIN_APPROVAL",
        candidate_token=result["selected_winner"],
        pool_size=len(pool),
        pool_snapshot=json.dumps(pool),
    )
    db.add(draw)
    db.commit()
    db.refresh(draw)
    return {"success": True, "draw": _draw_dict(db, draw)}


@router.post("/admin-decision")
def admin_decision(
    data: DecisionRequest,
    db: Session = Depends(get_db),
    admin: models.User = Depends(verify_admin),
):
    draw = db.query(models.Draw).filter(models.Draw.id == data.draw_id).first()
    if draw is None:
        raise HTTPException(status_code=404, detail="Draw nahi mila.")
    if draw.status != "PENDING_ADMIN_APPROVAL":
        raise HTTPException(status_code=400, detail="Is draw ka faisla pehle hi ho chuka hai.")

    result = run_decision(draw.candidate_token, data.approve)
    draw.status = result["status"]
    draw.decided_at = datetime.now(timezone.utc)
    draw.decided_by = admin.email
    db.commit()
    db.refresh(draw)
    return {"success": True, "draw": _draw_dict(db, draw)}


@router.get("/draws")
def draw_history(db: Session = Depends(get_db), admin: models.User = Depends(verify_admin)):
    draws = db.query(models.Draw).order_by(models.Draw.id.desc()).limit(50).all()
    return {"draws": [_draw_dict(db, d) for d in draws]}