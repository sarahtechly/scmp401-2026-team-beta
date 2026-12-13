"""Register, login, MFA, logout and require_auth().  Owner: Aryan (Back-End & Security Lead)."""
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
import jwt
import pyotp
from flask import Blueprint, current_app, g, jsonify, request

import audit
from db import get_db, new_id, now_iso, transaction
from errors import ApiError

auth_bp = Blueprint("auth", __name__)

JWT_SECRET = os.environ.get("JWT_SECRET") or secrets.token_hex(32)
REVOKED = set()

ACCESS_SECONDS = 30 * 60
MFA_SECONDS = 5 * 60
MAX_FAILURES = 3
FAILURE_WINDOW = timedelta(minutes=5)
LOCK_TIME = timedelta(minutes=15)
RATE_MAX = 30
RATE_WINDOW = 15 * 60
DEMO_MFA_CODE = "123456"      # test value from the team rules: remove in a real bank

_rate_lock = threading.Lock()




def hash_password(pw):
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt(12)).decode()


# Checked when the user ID is unknown, so both cases take about the same time.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def add_security_headers(app):
    @app.after_request
    def set_headers(response):
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cache-Control"] = "no-store"
        return response


def rate_limited(fn):
    """Max 30 requests per 15 minutes per IP, shared by register, login and mfa/verify."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        now = time.monotonic()
        with _rate_lock:
            # kept on the app object, so every new app (e.g. each test) starts empty
            hits = current_app.extensions.setdefault("login_hits", {})
            recent = [t for t in hits.get(request.remote_addr, []) if now - t < RATE_WINDOW]
            allowed = len(recent) < RATE_MAX
            if allowed:
                recent.append(now)
            hits[request.remote_addr] = recent
        if not allowed:
            raise ApiError(429, "ERR_RATE_LIMITED", "Too many attempts. Try again later.")
        return fn(*args, **kwargs)
    return wrapper


def _body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "ERR_VALIDATION", "Request body must be a JSON object.")
    return body


def _text(body, field, max_length=200):
    value = body.get(field)
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise ApiError(400, "ERR_VALIDATION", f"'{field}' is missing or too long.", {"field": field})
    return value.strip()


def _password(body):
    """The password exactly as typed (never stripped)."""
    value = body.get("password")
    if not isinstance(value, str) or not value:
        raise ApiError(400, "ERR_VALIDATION", "'password' is required.", {"field": "password"})
    return value


def _token(user, purpose, seconds):
    now = datetime.now(timezone.utc)
    claims = {"sub": user["user_id"], "purpose": purpose, "jti": new_id(),
              "iat": now, "exp": now + timedelta(seconds=seconds)}
    if purpose == "access":
        claims.update(role=user["role"], name=user["full_name"])
    return jwt.encode(claims, JWT_SECRET, algorithm="HS256")


@auth_bp.post("/auth/register")
@rate_limited
def register():
    body = _body()
    username = _text(body, "username", 50)
    full_name = _text(body, "full_name", 100)
    email = _text(body, "email", 254).lower()
    password = _password(body)
    phone = body.get("phone") or None

    if not re.fullmatch(r"[A-Za-z0-9_.-]{3,50}", username):
        raise ApiError(400, "ERR_VALIDATION", "User ID: 3-50 letters, digits, dot, dash or underscore.",
                       {"field": "username"})
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ApiError(400, "ERR_VALIDATION", "Enter a valid email address.", {"field": "email"})
    if phone is not None and (not isinstance(phone, str) or not re.fullmatch(r"\+?[0-9 ()-]{5,20}", phone)):
        raise ApiError(400, "ERR_VALIDATION", "Enter a valid phone number.", {"field": "phone"})
    if (len(password) < 10 or len(password.encode()) > 72        # BCrypt only reads 72 bytes
            or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password)):
        raise ApiError(400, "ERR_VALIDATION",
                       "Password: at least 10 characters with a letter and a number (max 72 bytes).",
                       {"field": "password"})

    duplicate = ApiError(409, "ERR_DUPLICATE", "That user ID or email is already registered.")
    user = {"user_id": new_id()}
    secret = pyotp.random_base32()
    password_hash = hash_password(password)
    with closing(get_db()) as conn:
        try:
            with transaction(conn):
                if conn.execute("SELECT 1 FROM users WHERE lower(username) = lower(?) OR lower(email) = ?",
                                (username, email)).fetchone():
                    raise duplicate
                conn.execute("""INSERT INTO users (user_id, username, full_name, email, phone,
                                password_hash, mfa_secret, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                             (user["user_id"], username, full_name, email, phone,
                              password_hash, secret, now_iso()))
                audit.record(conn, "USER_REGISTERED", user_id=user["user_id"],
                             username_attempted=username, ip=request.remote_addr)
        except sqlite3.IntegrityError:
            raise duplicate
    uri = pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name="SCMP401 Bank")
    return jsonify(user_id=user["user_id"], mfa_secret=secret, otpauth_uri=uri,
                   mfa_token=_token(user, "mfa", MFA_SECONDS)), 201




def _parse_time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def _time_text(moment):
    return moment.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _is_locked(user):
    if user["status"] != "LOCKED":
        return False
    return not user["locked_until"] or _parse_time(user["locked_until"]) > datetime.now(timezone.utc)


def _locked_error():
    return ApiError(403, "ERR_ACCOUNT_LOCKED", "Too many failed sign-ins. Try again in 15 minutes.")


def _reset_lock(conn, user_id):
    conn.execute("""UPDATE users SET failed_login_count = 0, first_failed_at = NULL, locked_until = NULL,
                    status = CASE WHEN status = 'LOCKED' THEN 'ACTIVE' ELSE status END
                    WHERE user_id = ?""", (user_id,))


def _count_failure(conn, user):
    """Adds one wrong password. Returns True if the account is now locked."""
    now = datetime.now(timezone.utc)
    first, count = user["first_failed_at"], user["failed_login_count"]
    if user["status"] == "LOCKED" or not first or now - _parse_time(first) > FAILURE_WINDOW:
        first, count = _time_text(now), 0       # old lock or old window: start again
    count += 1
    locked = count >= MAX_FAILURES
    conn.execute("""UPDATE users SET failed_login_count = ?, first_failed_at = ?,
                    locked_until = ?, status = ? WHERE user_id = ?""",
                 (count, first, _time_text(now + LOCK_TIME) if locked else None,
                  "LOCKED" if locked else "ACTIVE", user["user_id"]))
    return locked


@auth_bp.post("/auth/login")
@rate_limited
def login():
    body = _body()
    username = _text(body, "username", 50)
    password = _password(body).encode()
    ip = request.remote_addr
    invalid = ApiError(401, "ERR_INVALID_CREDENTIALS", "Wrong user ID or password.")

    with closing(get_db()) as conn:
        user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        # BCrypt is slow on purpose, so it runs outside the database lock
        stored = user["password_hash"] if user else _DUMMY_HASH
        correct = len(password) <= 72 and bcrypt.checkpw(password, stored.encode())

        error = None            # raised after the block: raising inside would roll back the counter
        with transaction(conn):
            if user:            # read again: a parallel request may have changed it
                user = conn.execute("SELECT * FROM users WHERE user_id = ?", (user["user_id"],)).fetchone()
            who = {"user_id": user["user_id"] if user else None, "username_attempted": username, "ip": ip}
            if not user or user["status"] == "DISABLED":
                audit.record(conn, "LOGIN_FAILED", outcome="FAILURE", **who)
                error = invalid
            elif _is_locked(user):
                audit.record(conn, "LOGIN_FAILED", outcome="FAILURE", details={"reason": "locked"}, **who)
                error = _locked_error()
            elif not correct:
                audit.record(conn, "LOGIN_FAILED", outcome="FAILURE", **who)
                error = invalid
                if _count_failure(conn, user):
                    audit.record(conn, "ACCOUNT_LOCKED", outcome="FAILURE", **who)
                    error = _locked_error()
            else:
                _reset_lock(conn, user["user_id"])
        if error:
            raise error
    return jsonify(mfa_required=True, mfa_token=_token(user, "mfa", MFA_SECONDS))


@auth_bp.post("/auth/mfa/verify")
@rate_limited
def mfa_verify():
    body = _body()
    mfa_token = _text(body, "mfa_token", 2000)
    code = _text(body, "code", 10)
    expired = ApiError(401, "ERR_INVALID_MFA", "Wrong or expired code.")
    try:
        claims = jwt.decode(mfa_token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise expired
    if claims.get("purpose") != "mfa" or claims["jti"] in REVOKED:
        raise expired

    with closing(get_db()) as conn:
        error = None
        with transaction(conn):
            user = conn.execute("SELECT * FROM users WHERE user_id = ?", (claims["sub"],)).fetchone()
            if not user or user["status"] == "DISABLED":
                raise expired
            if _is_locked(user):
                raise _locked_error()
            who = {"user_id": user["user_id"], "username_attempted": user["username"],
                   "ip": request.remote_addr}
            valid = code == DEMO_MFA_CODE or (
                re.fullmatch(r"[0-9]{6}", code) is not None
                and pyotp.TOTP(user["mfa_secret"]).verify(code, valid_window=1))
            if valid:
                conn.execute("UPDATE users SET mfa_enrolled = 1 WHERE user_id = ?", (user["user_id"],))
                audit.record(conn, "LOGIN_SUCCESS", **who)
            else:
                audit.record(conn, "MFA_FAILED", outcome="FAILURE", **who)
                error = expired
        if error:
            raise error

    REVOKED.add(claims["jti"])          # an mfa_token works for one successful sign-in only
    return jsonify(access_token=_token(user, "access", ACCESS_SECONDS), token_type="Bearer",
                   expires_in=ACCESS_SECONDS,
                   user={"user_id": user["user_id"], "role": user["role"], "name": user["full_name"]})




def require_auth(*roles):
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            header = request.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                raise ApiError(401, "ERR_UNAUTHORIZED", "Please sign in.")
            try:
                claims = jwt.decode(header[7:], JWT_SECRET, algorithms=["HS256"])
            except jwt.PyJWTError:
                raise ApiError(401, "ERR_UNAUTHORIZED", "Your session has expired.")
            if claims.get("purpose") != "access" or claims["jti"] in REVOKED:
                raise ApiError(401, "ERR_UNAUTHORIZED", "Your session has expired.")
            if roles and claims["role"] not in roles:          # deny by default
                raise ApiError(403, "ERR_FORBIDDEN", "You are not allowed to do this.")
            g.user = {"user_id": claims["sub"], "role": claims["role"],
                      "name": claims["name"], "jti": claims["jti"]}
            return fn(*args, **kwargs)
        return wrapper
    return decorator


@auth_bp.post("/auth/logout")
@require_auth()
def logout():
    REVOKED.add(g.user["jti"])
    with closing(get_db()) as conn:
        with transaction(conn):
            audit.record(conn, "LOGOUT", user_id=g.user["user_id"], ip=request.remote_addr)
    return "", 204
