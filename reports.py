import csv, io
import requests
from flask import (Blueprint, session, redirect, url_for, render_template,
                   request, flash, Response)
from payments import API, headers, confirm, connect

reports = Blueprint("reports", __name__)


@reports.before_request
def admin_only():
    if "admin" not in session:
        return redirect(url_for("admin_login"))


def transactions():
    db = connect()
    rows = db.execute("""
        SELECT p.reference, p.created, n.name AS nominee, c.name AS category,
               p.votes, p.amount / 100.0 AS amount, p.fees / 100.0 AS fees, p.status
        FROM payments p
        LEFT JOIN nominees n ON n.id = p.nominee_id
        LEFT JOIN categories c ON c.id = p.category_id
        ORDER BY p.id DESC""").fetchall()
    db.close()
    return rows


@reports.route("/admin/payments")
def manage_payments():
    rows = transactions()
    good = [r for r in rows if r["status"] == "success"]
    return render_template(
        "manage_payments.html", rows=rows, count=len(good),
        votes=sum(r["votes"] for r in good),
        amount=sum(r["amount"] for r in good),
        fees=sum(r["fees"] for r in good))


@reports.route("/admin/payments/check", methods=["POST"])
def check():
    reference = request.form["reference"]
    try:
        data = requests.get(API + "/verify/" + reference,
                            headers=headers(), timeout=20).json()["data"]
        db = connect()
        if data["status"] == "reversed":  # refunded in Paystack
            db.execute("UPDATE payments SET status = 'refunded' WHERE reference = ?",
                       (reference,))
        else:
            confirm(reference)
        db.execute("INSERT INTO audit_log (admin, action) VALUES (?, ?)",
                   (session["admin"], "Checked payment " + reference))
        db.commit()
        db.close()
        flash("Payment checked")
    except (requests.RequestException, ValueError, KeyError, TypeError):
        flash("Could not check with Paystack")
    return redirect(url_for("reports.manage_payments"))


@reports.route("/admin/payments/download")
def download():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Reference", "Date", "Nominee", "Category", "Votes",
                     "Amount GHS", "Charges GHS", "Status"])
    writer.writerows(r.values() for r in transactions())
    return Response(out.getvalue().encode("utf-8-sig"), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=payments.csv"})