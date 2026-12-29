from datetime import datetime, timezone
from flask import (Blueprint, request, session, redirect, url_for,
                   render_template, flash)
from db import connect

voting = Blueprint("voting", __name__)


def run(sql, params=()):
    db = connect()
    try:
        return db.execute(sql, params).fetchall()
    finally:
        db.close()


def settings():
    return {r["key"]: r["value"] for r in run("SELECT * FROM settings")}


def is_open():
    s = settings()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M")  # Ghana time
    return s["open"] == "1" and (not s["closes_at"] or now < s["closes_at"])


def status_text():
    closes = settings()["closes_at"].replace("T", " at ")
    if is_open():
        return "Voting is open" + (" until " + closes if closes else "")
    return "Voting is closed"


@voting.app_context_processor
def share():
    return {"voting_status": status_text}


@voting.before_app_request
def block_when_closed():
    if request.endpoint == "vote" and not is_open():
        return render_template("voting_closed.html")


@voting.route("/admin/voting", methods=["GET", "POST"])
def manage_voting():
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        action = request.form["action"]
        closes = request.form.get("closes_at", "")
        if action in ("open", "close"):
            run("UPDATE settings SET value = ? WHERE `key` = 'open'",
                ("1" if action == "open" else "0",))
        else:
            run("UPDATE settings SET value = ? WHERE `key` = 'closes_at'", (closes,))
        run("INSERT INTO audit_log (admin, action) VALUES (?, ?)",
            (session["admin"], f"Voting {action} {closes}"))
        flash("Saved")
        return redirect(url_for("voting.manage_voting"))
    return render_template("manage_voting.html", closes_at=settings()["closes_at"])


def standings():
    groups = []
    for c in run("SELECT * FROM categories WHERE active = 1 ORDER BY position, id"):
        people = [dict(r) for r in run("""
            SELECT n.name, n.code, n.photo, COALESCE(SUM(p.votes), 0) AS votes
            FROM nominees n LEFT JOIN payments p
                 ON p.nominee_id = n.id AND p.status = 'success'
            WHERE n.category_id = ? AND n.active = 1
            GROUP BY n.id ORDER BY votes DESC, n.name""", (c["id"],))]
        for person in people:  # equal votes share a position
            person["position"] = 1 + sum(o["votes"] > person["votes"] for o in people)
        leaders = [p["name"] for p in people if p["position"] == 1 and p["votes"] > 0]
        groups.append({"name": c["name"], "people": people,
                       "leader": " and ".join(leaders) or "No votes yet"})
    return groups