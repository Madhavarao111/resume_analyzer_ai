"""Administrator sign-in, reporting and account management."""

import hmac
import os
import secrets

from fastapi import APIRouter, Depends, Form, HTTPException, Request

import database as db
import gemini
import payments
from views import redirect, render

ADMIN_EMAIL = os.getenv("ADMIN_EMAIL") or "admin@resumeai.com"
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD")
router = APIRouter(include_in_schema=False)


def login_page(request, error=None):
    return render(request, "admin/login.html", configured=bool(ADMIN_PASSWORD), error=error)


@router.get("/admin/login")
def login(request: Request):
    if request.session.get("is_admin") and ADMIN_PASSWORD:
        return redirect("/admin")
    return login_page(request)


@router.post("/admin/login")
def sign_in(request: Request, email: str = Form(""), password: str = Form("")):
    valid = (ADMIN_PASSWORD and email.strip().lower() == ADMIN_EMAIL.lower()
             and hmac.compare_digest(password.encode(), ADMIN_PASSWORD.encode()))
    if not valid:
        return login_page(request, "Check your administrator email and password.")
    request.session.clear()
    request.session.update(is_admin=True, csrf=secrets.token_urlsafe(32))
    return redirect("/admin")


def require_admin(request: Request):
    if not ADMIN_PASSWORD or not request.session.get("is_admin"):
        raise HTTPException(303, headers={"Location": "/admin/login"})


protected = APIRouter(prefix="/admin", dependencies=[Depends(require_admin)])


def analyses(limit=-1):
    return db.rows("""
        SELECT a.id, a.filename, a.overall_score, a.ats_score, a.skills_score,
               a.job_fit_reason, a.keywords, a.created_at, u.name AS user_name
        FROM analyses a JOIN users u ON a.user_id = u.id
        ORDER BY a.id DESC LIMIT ?
    """, (None if db.POSTGRES and limit == -1 else limit,))


@protected.get("")
def dashboard(request: Request):
    accounts = db.one("SELECT COUNT(*) AS total, COUNT(*) FILTER (WHERE plan='pro') AS pro FROM users")
    stats = db.one("""
        SELECT COUNT(*) AS reports, ROUND(AVG(overall_score)) AS avg_score,
               COUNT(*) FILTER (WHERE created_at>=DATE('now')) AS today
        FROM analyses
    """)
    revenue = db.one("SELECT COALESCE(SUM(amount),0) AS paise FROM payment_orders WHERE status='paid'")
    services = {
        "Gemini coaching": bool(gemini.API_KEY),
        "Razorpay checkout": bool(payments.KEY_ID and payments.SECRET),
        "Payment webhook": bool(payments.WEBHOOK_SECRET),
    }
    return render(
        request, "admin/dashboard.html", accounts=accounts, stats=stats, services=services,
        revenue=revenue["paise"] / 100, recent=analyses(5),
        messages=db.rows("SELECT * FROM contact_messages ORDER BY id DESC LIMIT 3"),
    )


@protected.get("/users")
def users(request: Request):
    return render(request, "admin/users.html",
                  users=db.rows("SELECT id,name,email,plan,is_active,created_at FROM users ORDER BY id DESC"))


@protected.post("/user/{user_id}/{action}")
def update_user(request: Request, user_id: int, action: str, csrf: str = Form("")):
    if not csrf or not hmac.compare_digest(csrf.encode(), request.session.get("csrf", "").encode()):
        raise HTTPException(403, "Reload the users page and try again.")
    with db.connect() as conn:
        if action == "toggle":
            conn.execute("UPDATE users SET is_active=1-is_active WHERE id=?", (user_id,))
        elif action == "upgrade":
            conn.execute("UPDATE users SET plan=CASE plan WHEN 'pro' THEN 'free' ELSE 'pro' END WHERE id=?", (user_id,))
        elif action == "delete":
            conn.execute("DELETE FROM analyses WHERE user_id=?", (user_id,))
            conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        else:
            raise HTTPException(404)
    return redirect("/admin/users")


@protected.get("/analyses")
def all_analyses(request: Request):
    return render(request, "admin/analyses.html", analyses=analyses())


@protected.get("/payments")
def orders(request: Request):
    orders = db.rows("""
        SELECT p.*, u.email FROM payment_orders p JOIN users u ON p.user_id=u.id
        ORDER BY p.created_at DESC
    """)
    return render(request, "admin/payments.html", orders=orders)


@protected.get("/messages")
def messages(request: Request):
    return render(request, "admin/messages.html",
                  messages=db.rows("SELECT * FROM contact_messages ORDER BY id DESC"))


router.include_router(protected)
