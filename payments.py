"""Razorpay Checkout. Pro is a single purchase, priced on the server in paise."""

import hashlib
import hmac
import os

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

import database as db
from views import redirect, render, require_user

router = APIRouter(tags=["Payments"])
KEY_ID = os.getenv("RAZORPAY_KEY_ID")
SECRET = os.getenv("RAZORPAY_KEY_SECRET")
WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET")
PRICE = 9900
CURRENCY = "INR"


class Checkout(BaseModel):
    razorpay_order_id: str = Field(pattern=r"^order_[a-zA-Z0-9]+$")
    razorpay_payment_id: str = Field(pattern=r"^pay_[a-zA-Z0-9]+$")
    razorpay_signature: str = Field(pattern=r"^[a-f0-9]{64}$")


def gateway(method, path, **kwargs):
    if not KEY_ID or not SECRET:
        raise HTTPException(503, "Online payments are not configured.")
    try:
        response = httpx.request(method, f"https://api.razorpay.com/v1/{path}",
                                 auth=(KEY_ID, SECRET), timeout=15, **kwargs)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, "Could not reach Razorpay. Please retry.") from exc


def valid_signature(secret, message, signature):
    expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.encode())


@router.get("/upgrade", include_in_schema=False)
def upgrade(request: Request, user=Depends(require_user)):
    if user["plan"] == "pro":
        return redirect("/dashboard")
    return render(request, "payment.html", user_name=user["name"], user_email=user["email"],
                  razorpay_key=KEY_ID if SECRET else None)


@router.post("/create-order")
def create_order(user=Depends(require_user)):
    if user["plan"] == "pro":
        raise HTTPException(409, "Your account is already Pro.")
    order = gateway("POST", "orders", json={"amount": PRICE, "currency": CURRENCY})
    if not order.get("id") or order.get("amount") != PRICE or order.get("currency") != CURRENCY:
        raise HTTPException(502, "Unexpected order details.")
    with db.connect() as conn:
        conn.execute("INSERT INTO payment_orders (order_id,user_id,amount,currency) VALUES (?,?,?,?)",
                     (order["id"], user["id"], PRICE, CURRENCY))
    return {"order_id": order["id"], "amount": PRICE, "currency": CURRENCY, "key": KEY_ID}


def activate(order, payment):
    """Only a captured payment for this stored order can change its owner's plan."""
    if (payment.get("order_id") != order["order_id"] or not payment.get("id")
            or payment.get("amount") != order["amount"] or payment.get("currency") != order["currency"]
            or payment.get("amount_refunded", 0)):
        raise HTTPException(400, "Payment details do not match the order.")
    if payment.get("status") != "captured":
        raise HTTPException(409, "Payment is awaiting capture. Retry verification without paying again.")

    with db.connect() as conn:
        update = conn.execute("""
            UPDATE payment_orders SET status='paid', payment_id=?, paid_at=CURRENT_TIMESTAMP
            WHERE order_id=? AND status='created'
        """, (payment["id"], order["order_id"]))
        if update.rowcount:
            conn.execute("UPDATE users SET plan='pro' WHERE id=?", (order["user_id"],))
    return {"success": True}


@router.post("/verify-payment")
def verify_payment(details: Checkout, user=Depends(require_user)):
    if not SECRET or not KEY_ID:
        raise HTTPException(503, "Online payments are not configured.")
    order = db.one("SELECT * FROM payment_orders WHERE order_id=? AND user_id=?",
                   (details.razorpay_order_id, user["id"]))
    if not order:
        raise HTTPException(404, "Unknown order.")
    payment_id = details.razorpay_payment_id
    message = f"{order['order_id']}|{payment_id}".encode()
    if not valid_signature(SECRET, message, details.razorpay_signature):
        raise HTTPException(400, "Invalid payment signature.")
    payment = gateway("GET", f"payments/{payment_id}")
    if payment.get("id") != payment_id:
        raise HTTPException(400, "Unexpected payment ID.")
    return activate(order, payment)


@router.post("/webhooks/razorpay")
async def webhook(request: Request):
    """Recover captured payments even when the customer closes Checkout."""
    if not WEBHOOK_SECRET:
        raise HTTPException(503, "Webhook is not configured.")
    signature = request.headers.get("x-razorpay-signature", "")
    if not valid_signature(WEBHOOK_SECRET, await request.body(), signature):
        raise HTTPException(400, "Invalid webhook signature.")
    event = await request.json()
    if event["event"] == "payment.captured":
        payment = event["payload"]["payment"]["entity"]
        order = await run_in_threadpool(db.one, "SELECT * FROM payment_orders WHERE order_id=?",
                                        (payment.get("order_id"),))
        if order:
            return await run_in_threadpool(activate, order, payment)
    return {"ignored": True}


@router.get("/payment-success", include_in_schema=False)
def payment_success(request: Request, user=Depends(require_user)):
    if user["plan"] != "pro":
        return redirect("/upgrade")
    return render(request, "payment_success.html", user_name=user["name"])
