import os
import secrets
import pymysql
from uuid import uuid4
from dotenv import load_dotenv
from flask import (Flask, render_template, request, session, redirect,
                   url_for, abort, flash)
from PIL import Image, ImageOps
from werkzeug.security import check_password_hash
from payments import payments, start_payment
from voting import voting, standings
from reports import reports
from analytics import analytics
from security import secure
from db import connect, query, BASE

load_dotenv()
app = Flask(__name__)
app.secret_key = os.environ["SECRET_KEY"]
app.register_blueprint(payments)
app.register_blueprint(voting)
app.register_blueprint(reports)
app.register_blueprint(analytics)
secure(app)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB upload limit
UPLOADS = os.path.join(BASE, "static", "uploads")
os.makedirs(UPLOADS, exist_ok=True)

VOTING_STATUS = "Voting has not opened yet"
ANNOUNCEMENT = "The date for the Dinner and Awards will be announced soon."


# ---------- Database helpers ----------
def execute(sql, params=()):
    db = connect()
    try:
        db.execute(sql, params)
    finally:
        db.close()


def log(action):
    execute("INSERT INTO audit_log (admin, action) VALUES (?, ?)",
            (session["admin"], action))


def save_photo(upload):
    """Shrink an uploaded photo, save it and return its file name."""
    picture = ImageOps.exif_transpose(Image.open(upload)).convert("RGB")
    picture.thumbnail((800, 800))
    filename = uuid4().hex + ".jpg"
    picture.save(os.path.join(UPLOADS, filename))
    return filename


# ---------- Form protection ----------
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


app.jinja_env.globals["csrf_token"] = csrf_token


@app.before_request
def check_csrf():
    # Paystack's webhook has its own signature check
    if request.method == "POST" and request.path != "/paystack/webhook":
        token = session.get("csrf")
        if not token or token != request.form.get("csrf"):
            abort(400)


# ---------- Public pages ----------
@app.route("/")
def home():
    return render_template("index.html", status=VOTING_STATUS,
                           announcement=ANNOUNCEMENT)


@app.route("/nominees")
def nominees():
    categories = [row["name"] for row in query(
        "SELECT name FROM categories WHERE active = 1 ORDER BY position, id")]
    people = query("""
        SELECT nominees.code, nominees.name, nominees.photo,
               categories.name AS category
        FROM nominees JOIN categories ON nominees.category_id = categories.id
        WHERE nominees.active = 1 ORDER BY nominees.code""")
    return render_template("nominees.html", categories=categories, nominees=people)


@app.route("/vote/<code>", methods=["GET", "POST"])
def vote(code):
    rows = query("""
        SELECT nominees.*, categories.name AS category
        FROM nominees JOIN categories ON nominees.category_id = categories.id
        WHERE nominees.code = ? AND nominees.active = 1
              AND categories.active = 1""", (code,))
    if not rows:
        abort(404)
    if request.method == "POST":
        votes = request.form.get("votes", type=int)
        if votes and votes > 0:
            return start_payment(rows[0], votes)
        flash("Enter a whole number, 1 or more")
        return redirect(url_for("vote", code=code))
    return render_template("vote.html", person=rows[0])


@app.route("/results")
def results():
    return render_template("results.html", groups=standings())


# ---------- Login and dashboard ----------
@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        rows = query("SELECT * FROM admins WHERE username = ?",
                     (request.form["username"],))
        if rows and check_password_hash(rows[0]["password_hash"],
                                        request.form["password"]):
            session.clear()
            session["admin"] = rows[0]["username"]
            return redirect(url_for("dashboard"))
        error = "Wrong username or password"
    return render_template("admin_login.html", error=error)


@app.route("/admin")
def dashboard():
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    return render_template(
        "admin_dashboard.html",
        total_nominees=query("SELECT COUNT(*) AS n FROM nominees")[0]["n"],
        total_categories=query("SELECT COUNT(*) AS n FROM categories")[0]["n"])


@app.route("/admin/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("admin_login"))


# ---------- Nominees ----------
@app.route("/admin/nominees", methods=["GET", "POST"])
def manage_nominees():
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        code = request.form["code"].strip().upper()
        name = request.form["name"].strip()
        try:
            if not code.isalnum() or not name:
                raise ValueError
            if query("SELECT id FROM nominees WHERE code = ?", (code,)):
                flash("That code is already used")
            else:
                filename = save_photo(request.files["photo"])
                execute("INSERT INTO nominees (code, name, category_id, photo) "
                        "VALUES (?, ?, ?, ?)",
                        (code, name, int(request.form["category"]), filename))
                log("Added nominee " + code)
                flash("Nominee added")
        except (OSError, ValueError):
            flash("Check the name, code (letters and numbers only) and photo")
        return redirect(url_for("manage_nominees"))
    return render_template(
        "manage_nominees.html",
        categories=query("SELECT * FROM categories WHERE active = 1 ORDER BY position"),
        nominees=query("SELECT * FROM nominees ORDER BY code"))


@app.route("/admin/nominees/<int:nominee_id>/toggle", methods=["POST"])
def toggle_nominee(nominee_id):
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    execute("UPDATE nominees SET active = 1 - active WHERE id = ?", (nominee_id,))
    log(f"Changed status of nominee ID {nominee_id}")
    return redirect(url_for("manage_nominees"))


@app.route("/admin/nominees/<int:nominee_id>/edit", methods=["GET", "POST"])
def edit_nominee(nominee_id):
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    rows = query("SELECT * FROM nominees WHERE id = ?", (nominee_id,))
    if not rows:
        abort(404)
    person = rows[0]
    if request.method == "POST":
        name = request.form["name"].strip()
        filename = person["photo"]
        upload = request.files["photo"]
        try:
            if not name:
                raise ValueError
            if upload.filename:
                filename = save_photo(upload)
            execute("UPDATE nominees SET name = ?, category_id = ?, photo = ? "
                    "WHERE id = ?",
                    (name, int(request.form["category"]), filename, nominee_id))
            log(f"Edited nominee {person['code']}")
            flash("Changes saved")
            return redirect(url_for("manage_nominees"))
        except (OSError, ValueError):
            flash("Check the name and photo")
    return render_template(
        "edit_nominee.html", person=person,
        categories=query("SELECT * FROM categories WHERE active = 1 OR id = ?",
                         (person["category_id"],)))


# ---------- Categories ----------
@app.route("/admin/categories", methods=["GET", "POST"])
def manage_categories():
    if "admin" not in session:
        return redirect(url_for("admin_login"))
    if request.method == "POST":
        action = request.form["action"]
        name = request.form.get("name", "").strip()
        cid = request.form.get("id", type=int)
        try:
            if action in ("add", "rename") and not name:
                flash("Enter a category name")
                return redirect(url_for("manage_categories"))
            if action == "add":
                top = query("SELECT COALESCE(MAX(position), 0) AS n FROM categories")[0]["n"]
                execute("INSERT INTO categories (name, position) VALUES (?, ?)",
                        (name, top + 1))
            elif action == "rename":
                execute("UPDATE categories SET name = ? WHERE id = ?", (name, cid))
            elif action == "toggle":
                execute("UPDATE categories SET active = 1 - active WHERE id = ?", (cid,))
            elif action == "up":
                ids = [r["id"] for r in
                       query("SELECT id FROM categories ORDER BY position, id")]
                i = ids.index(cid)
                if i > 0:
                    ids[i - 1], ids[i] = ids[i], ids[i - 1]
                for position, category_id in enumerate(ids, 1):
                    execute("UPDATE categories SET position = ? WHERE id = ?",
                            (position, category_id))
            log(f"Category {action}: {name}")
            flash("Saved")
        except pymysql.IntegrityError:
            flash("That category already exists")
        return redirect(url_for("manage_categories"))
    return render_template(
        "manage_categories.html",
        categories=query("SELECT * FROM categories ORDER BY position, id"))


if __name__ == "__main__":
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")  # must stay at the very bottom