import hashlib, hmac, os, time, uuid
import requests
from flask import Blueprint, request, redirect, url_for, render_template, flash
from db import connect, query

payments = Blueprint("payments", __name__)
API = "https://api.paystack.co/transaction"


def headers():
    return {"Authorization": "Bearer " + os.environ["PAYSTACK_SECRET_KEY"]}


def start_payment(person, votes):
    reference = "HIMSAG-" + uuid.uuid4().hex
    amount = votes * 100  # Paystack counts in pesewas
    db = connect()
    db.execute("INSERT INTO payments (reference, nominee_id, category_id, votes, amount) "
               "VALUES (?, ?, ?, ?, ?)",
               (reference, person["id"], person["category_id"], votes, amount))
    db.commit()
    db.close()
    try:
        result = requests.post(API + "/initialize", headers=headers(), timeout=20, json={
            "email": reference + "@" + os.environ.get("EMAIL_DOMAIN", "example.com"),
            "amount": amount, "currency": "GHS", "reference": reference,
            "callback_url": url_for("payments.callback", _external=True)}).json()
        if result["status"]:
            return redirect(result["data"]["authorization_url"])
        flash("Paystack: " + result["message"])
    except (requests.RequestException, ValueError):
        flash("Could not reach Paystack. Please try again.")
    return redirect(url_for("vote", code=person["code"]))


def find(reference):
    rows = query("SELECT * FROM payments WHERE reference = ?", (reference,))
    return rows[0] if rows else None


def confirm(reference):
    """Ask Paystack what really happened, then update our record."""
    row = find(reference)
    if not row or row["status"] in ("success", "refunded"):
        return row
    try:
        data = requests.get(API + "/verify/" + reference,
                            headers=headers(), timeout=20).json()["data"]
        status = data["status"]
        paid = data.get("requested_amount") or data["amount"]
        if status == "success" and (paid != row["amount"] or data["currency"] != "GHS"):
            status = "amount mismatch"
        db = connect()
        # One step, so a late answer can never overwrite success or a refund
        db.execute("UPDATE payments SET status = ?, fees = ? WHERE reference = ? "
                   "AND status NOT IN ('success', 'refunded')",
                   (status, data.get("fees") or 0, reference))
        db.close()
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass  # stays unconfirmed; can be checked again
    return find(reference)


def genuine(body):
    """Check that a webhook really came from Paystack."""
    header = request.headers.get("Paystack-Signature", "")
    secret = os.environ.get("PAYSTACK_WEBHOOK_SECRET", "")
    if header and secret:  # newer method
        parts = [p.split("=", 1) for p in header.split(",") if "=" in p]
        t = next((v for k, v in parts if k == "t"), "0")
        expected = hmac.new(secret.encode(), t.encode() + b"." + body,
                            hashlib.sha512).hexdigest()
        return (t.isdigit() and abs(time.time() - int(t)) <= 300 and any(
            hmac.compare_digest(expected, v.split(":", 1)[-1])
            for k, v in parts if k == "v1"))
    # older method
    expected = hmac.new(os.environ["PAYSTACK_SECRET_KEY"].encode(),
                        body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, request.headers.get("x-paystack-signature", ""))


@payments.route("/payment/callback")
def callback():
    payment = confirm(request.args.get("reference", ""))
    return render_template("payment_result.html", payment=payment)


@payments.route("/paystack/webhook", methods=["POST"])
def webhook():
    if not genuine(request.get_data()):
        return "bad signature", 401
    event = request.get_json()
    data = event["data"]
    if event["event"] == "charge.success":
        row = confirm(data["reference"])
        if row and row["status"] in ("pending", "ongoing", "processing", "queued"):
            return "try again", 503
    elif event["event"] == "refund.processed":
        db = connect()
        db.execute("UPDATE payments SET status = 'refunded' WHERE reference = ?",
                   (data["transaction_reference"],))
        db.commit()
        db.close()
    return "ok"