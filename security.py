import os, re, time
from flask import request, session

failures = {}  # failed logins per IP
attempts = {}  # payment starts per IP


def recent(store, ip, seconds):
    now = time.time()
    store[ip] = [t for t in store.get(ip, []) if now - t < seconds]
    return store[ip]


def visitor():
    """The real visitor address. TRUST_PROXY=1 only on PythonAnywhere."""
    if os.environ.get("TRUST_PROXY") == "1":
        return request.headers.get("X-Real-IP", request.remote_addr)
    return request.remote_addr


def secure(app):
    live = os.environ.get("HTTPS") == "1"
    app.config.update(SESSION_COOKIE_SAMESITE="Lax", SESSION_COOKIE_SECURE=live)

    @app.before_request
    def protect():
        now = time.time()
        if "admin" in session:
            if now - session.get("seen", now) > 1800:
                session.clear()
            else:
                session["seen"] = now
        if request.method != "POST":
            return
        ip = visitor()
        if request.endpoint == "admin_login" and len(recent(failures, ip, 900)) >= 5:
            return "Too many attempts. Try again in 15 minutes.", 429
        if request.endpoint == "vote":
            if len(recent(attempts, ip, 60)) >= 100:
                return "Too many requests. Wait a minute.", 429
            attempts[ip].append(now)
            if (request.form.get("votes", type=int) or 0) > 100000:
                return "Please buy 100,000 votes or fewer at a time.", 400
        if (request.endpoint == "reports.check" and not re.fullmatch(
                r"HIMSAG-[0-9a-f]{32}", request.form.get("reference", ""))):
            return "Invalid reference", 400
        if any(len(v) > 200 for v in request.form.values()) \
                and request.path != "/paystack/webhook":
            return "Input too long", 400

    @app.after_request
    def finish(response):
        if (request.endpoint == "admin_login" and request.method == "POST"
                and response.status_code == 200):
            failures.setdefault(visitor(), []).append(time.time())
        h = response.headers
        h["X-Frame-Options"] = "DENY"
        h["X-Content-Type-Options"] = "nosniff"
        h["Referrer-Policy"] = "strict-origin-when-cross-origin"
        h["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        h["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://cdnjs.cloudflare.com; "
            "font-src 'self' https://fonts.gstatic.com https://cdnjs.cloudflare.com; "
            "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        if request.path.startswith("/admin"):
            h["Cache-Control"] = "no-store"
        if live:
            h["Strict-Transport-Security"] = "max-age=31536000"
        return response