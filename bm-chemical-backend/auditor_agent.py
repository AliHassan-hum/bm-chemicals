"""
Qurandazi lucky-draw engine (LangGraph).

Pehle MemorySaver (RAM) mein state thi, jo Vercel serverless par requests ke beech kho jati hai.
Ab draw ko do alag graphs mein baanta hai aur beech ka "pause" (admin approval) PostgreSQL ki
`draws` table sambhalti hai:

  1) selection graph : audit_pool -> select_candidate   (candidate chun kar ruk jata hai)
  2) decision graph  : finalize_winner                  (admin ke Approve/Reject ke baad chalta hai)
"""
import secrets
from typing import TypedDict, Dict, Any, List
from langgraph.graph import StateGraph, END

# Cryptographically secure random (random.choice se behtar, predict nahi kiya ja sakta)
_rng = secrets.SystemRandom()


class QurandaziState(TypedDict):
    candidate_tokens: List[str]
    selected_winner: str
    admin_approved: bool
    status: str
    rejection_reason: str


# --- Node 1: pool audit (khali / duplicate tokens hatao) ---
def collect_and_audit_tokens_node(state: QurandaziState) -> Dict[str, Any]:
    tokens = list(dict.fromkeys(t for t in state.get("candidate_tokens", []) if t))
    if not tokens:
        return {
            "candidate_tokens": [],
            "status": "REJECTED",
            "rejection_reason": "Pool mein koi eligible token nahi hai.",
        }
    return {"candidate_tokens": tokens, "status": "TOKENS_READY"}


# --- Node 2: random candidate ---
def select_winner_candidate_node(state: QurandaziState) -> Dict[str, Any]:
    picked = _rng.choice(state["candidate_tokens"])
    return {"selected_winner": picked, "status": "WAITING_FOR_ADMIN_APPROVAL"}


# --- Node 3: admin ke faisle ke baad ---
def finalize_winner_node(state: QurandaziState) -> Dict[str, Any]:
    if state.get("admin_approved"):
        return {"status": "WINNER_ANNOUNCED"}
    return {"status": "DRAW_REJECTED_BY_ADMIN", "selected_winner": ""}


def _after_audit(state: QurandaziState) -> str:
    return END if state.get("status") == "REJECTED" else "select_candidate"


# --- Graph 1: selection ---
_selection = StateGraph(QurandaziState)
_selection.add_node("audit_pool", collect_and_audit_tokens_node)
_selection.add_node("select_candidate", select_winner_candidate_node)
_selection.set_entry_point("audit_pool")
_selection.add_conditional_edges("audit_pool", _after_audit)
_selection.add_edge("select_candidate", END)
selection_app = _selection.compile()

# --- Graph 2: decision ---
_decision = StateGraph(QurandaziState)
_decision.add_node("finalize_winner", finalize_winner_node)
_decision.set_entry_point("finalize_winner")
_decision.add_edge("finalize_winner", END)
decision_app = _decision.compile()


def run_selection(token_pool: List[str]) -> Dict[str, Any]:
    """Pool se candidate chunta hai. Result mein status aur selected_winner hota hai."""
    return selection_app.invoke({
        "candidate_tokens": token_pool,
        "selected_winner": "",
        "admin_approved": False,
        "status": "STARTED",
        "rejection_reason": "",
    })


def run_decision(candidate: str, approved: bool) -> Dict[str, Any]:
    """Admin ka faisla lagata hai (approve = winner announce, reject = draw cancel)."""
    return decision_app.invoke({
        "candidate_tokens": [candidate],
        "selected_winner": candidate,
        "admin_approved": approved,
        "status": "WAITING_FOR_ADMIN_APPROVAL",
        "rejection_reason": "",
    })