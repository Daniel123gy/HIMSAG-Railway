from collections import Counter
from flask import Blueprint, session, redirect, url_for, render_template
from payments import connect

analytics = Blueprint("analytics", __name__)


@analytics.route("/admin/analytics")
def show():
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    db = connect()
    rows = db.execute("""
        SELECT p.votes, p.amount, p.status, p.created, c.name AS category
        FROM payments p LEFT JOIN categories c ON c.id = p.category_id
        ORDER BY p.created""").fetchall()
    db.close()
    good = [r for r in rows if r["status"] == "success"]

    daily, hourly, categories = Counter(), Counter(), Counter()
    sizes = dict.fromkeys(["1", "2-5", "6-10", "11-50", "51+"], 0)
    for r in good:
        v = r["votes"]
        daily[r["created"][:10]] += v           # date part
        hourly[int(r["created"][11:13])] += v   # hour part
        categories[r["category"] or "Unknown"] += v
        size = ("1" if v == 1 else "2-5" if v <= 5 else
                "6-10" if v <= 10 else "11-50" if v <= 50 else "51+")
        sizes[size] += 1

    def chart(title, kind, data):
        return {"title": title, "type": kind,
                "labels": list(data.keys()), "values": list(data.values())}

    charts = [
        chart("Votes per day", "line", daily),
        chart("Votes by category", "bar", categories),
        chart("Payment status", "bar", Counter(r["status"] for r in rows)),
        chart("Purchases by number of votes", "bar", sizes),
        chart("Votes by hour (Ghana time)", "bar",
              {f"{h:02d}:00": hourly[h] for h in range(24)}),
    ]
    return render_template(
        "analytics.html", charts=charts, count=len(good),
        votes=sum(r["votes"] for r in good),
        revenue=sum(r["amount"] for r in good) / 100)