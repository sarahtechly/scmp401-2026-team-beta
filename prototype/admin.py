"""Bank administrator endpoints.  Owner: Aryan (Back-End & Security Lead)."""
import re
from contextlib import closing

from flask import Blueprint, g, jsonify, request

import audit
from auth import require_auth
from bank import account_json
from db import get_db, now_iso, transaction
from errors import ApiError
from money import to_amount

admin_bp = Blueprint("admin", __name__)

_ACCOUNTS = """SELECT a.*, t.min_balance_cents, t.annual_interest_bp
               FROM accounts a JOIN account_types t ON t.type_code = a.type_code"""


def _body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "ERR_VALIDATION", "Request body must be a JSON object.")
    return body


@admin_bp.get("/admin/customers")
@require_auth("BANK_ADMIN")
def customers():
    search = (request.args.get("search") or "").strip()
    like = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    with closing(get_db()) as conn:
        users = conn.execute(
            """SELECT user_id, username, full_name, email,
                      CASE WHEN status = 'LOCKED' AND locked_until <= ? THEN 'ACTIVE'
                           ELSE status END AS status
               FROM users WHERE role = 'CUSTOMER'
                 AND (full_name LIKE ? ESCAPE '\\' OR username LIKE ? ESCAPE '\\' OR email LIKE ? ESCAPE '\\')
               ORDER BY full_name""", (now_iso(), like, like, like)).fetchall()
        result = []
        for user in users:
            rows = conn.execute(_ACCOUNTS + " WHERE a.user_id = ? ORDER BY a.created_at, a.account_number",
                                (user["user_id"],)).fetchall()
            result.append({**dict(user), "accounts": [account_json(r) for r in rows]})
    return jsonify(customers=result)


def _set_status(account_id, status, event, reason):
    with closing(get_db()) as conn:
        with transaction(conn):
            account = conn.execute("SELECT status FROM accounts WHERE account_id = ?", (account_id,)).fetchone()
            if account is None:
                raise ApiError(404, "ERR_NOT_FOUND", "Account was not found.")
            if account["status"] == "CLOSED":
                raise ApiError(409, "ERR_ACCOUNT_INACTIVE", "The account is closed.")
            conn.execute("UPDATE accounts SET status = ? WHERE account_id = ?", (status, account_id))
            audit.record(conn, event, user_id=g.user["user_id"], account_id=account_id,
                         ip=request.remote_addr, details={"reason": reason} if reason else None)
        row = conn.execute(_ACCOUNTS + " WHERE a.account_id = ?", (account_id,)).fetchone()
    return jsonify(account_json(row))


def _reason(required):
    body = request.get_json(silent=True)
    value = body.get("reason") if isinstance(body, dict) else None
    text = value.strip() if isinstance(value, str) else ""
    if len(text) > 200 or (required and len(text) < 5):
        raise ApiError(400, "ERR_VALIDATION", "Give a reason of 5 to 200 characters.", {"field": "reason"})
    return text


@admin_bp.post("/admin/accounts/<account_id>/freeze")
@require_auth("BANK_ADMIN")
def freeze(account_id):
    return _set_status(account_id, "FROZEN", "ACCOUNT_FROZEN", _reason(required=True))


@admin_bp.post("/admin/accounts/<account_id>/unfreeze")
@require_auth("BANK_ADMIN")
def unfreeze(account_id):
    return _set_status(account_id, "ACTIVE", "ACCOUNT_UNFROZEN", _reason(required=False))


@admin_bp.post("/admin/users/<user_id>/unlock")
@require_auth("BANK_ADMIN")
def unlock(user_id):
    with closing(get_db()) as conn:
        with transaction(conn):
            user = conn.execute("SELECT status FROM users WHERE user_id = ?", (user_id,)).fetchone()
            if user is None:
                raise ApiError(404, "ERR_NOT_FOUND", "User was not found.")
            conn.execute("""UPDATE users SET failed_login_count = 0, first_failed_at = NULL, locked_until = NULL,
                            status = CASE WHEN status = 'LOCKED' THEN 'ACTIVE' ELSE status END
                            WHERE user_id = ?""", (user_id,))
            audit.record(conn, "USER_UNLOCKED", user_id=g.user["user_id"], ip=request.remote_addr,
                         details={"unlocked_user_id": user_id})
        status = conn.execute("SELECT status FROM users WHERE user_id = ?", (user_id,)).fetchone()["status"]
    return jsonify(user_id=user_id, status=status)


def _parameter_json(row):
    bp = row["annual_interest_bp"]
    return {"type_code": row["type_code"], "display_name": row["display_name"],
            "default_overdraft": to_amount(row["default_overdraft_cents"]),
            "min_balance": to_amount(row["min_balance_cents"]),
            "annual_interest_rate": f"{bp // 100}.{bp % 100:02d}",
            "updated_at": row["updated_at"], "updated_by": row["updated_by"]}


@admin_bp.get("/admin/parameters")
@require_auth("BANK_ADMIN")
def parameters():
    with closing(get_db()) as conn:
        rows = conn.execute("SELECT * FROM account_types ORDER BY type_code").fetchall()
    return jsonify(parameters=[_parameter_json(r) for r in rows])


def _hundredths(value, field, maximum):
    """'250.50' -> 25050. Unlike to_cents(), zero is allowed."""
    text = str(value).strip()
    if re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,2})?", text):
        whole, _, fraction = text.partition(".")
        number = int(whole) * 100 + int(fraction.ljust(2, "0"))
        if number <= maximum:
            return number
    raise ApiError(400, "ERR_VALIDATION",
                   f"'{field}' must be between 0 and {to_amount(maximum)}, with at most 2 decimals.",
                   {"field": field})


# JSON field -> (column, account types that may change it, highest value in hundredths)
_FIELDS = {
    "default_overdraft": ("default_overdraft_cents", "CURRENT", 50_000),
    "min_balance": ("min_balance_cents", "SAVINGS", 100_000_000),
    "annual_interest_rate": ("annual_interest_bp", "SAVINGS", 2_000),
}


@admin_bp.put("/admin/parameters/<type_code>")
@require_auth("BANK_ADMIN")
def change_parameters(type_code):
    body = _body()
    changes = {}
    with closing(get_db()) as conn:
        with transaction(conn):
            before = conn.execute("SELECT * FROM account_types WHERE type_code = ?", (type_code,)).fetchone()
            if before is None:
                raise ApiError(404, "ERR_NOT_FOUND", "Account type was not found.")
            for field, value in body.items():
                column, allowed_type, maximum = _FIELDS.get(field, (None, None, None))
                if allowed_type != type_code:
                    raise ApiError(400, "ERR_VALIDATION", f"'{field}' cannot be changed for {type_code}.",
                                   {"field": field})
                changes[column] = _hundredths(value, field, maximum)
            if not changes:
                raise ApiError(400, "ERR_VALIDATION", "Nothing to change.")
            # column names come from _FIELDS only, never from the request
            sets = ", ".join(f"{column} = ?" for column in changes)
            conn.execute(f"UPDATE account_types SET {sets}, updated_at = ?, updated_by = ? WHERE type_code = ?",
                         (*changes.values(), now_iso(), g.user["user_id"], type_code))
            after = conn.execute("SELECT * FROM account_types WHERE type_code = ?", (type_code,)).fetchone()
            old, new = _parameter_json(before), _parameter_json(after)
            changed = [f for f, (column, _, _) in _FIELDS.items() if column in changes]
            audit.record(conn, "PARAMETERS_CHANGED", user_id=g.user["user_id"], ip=request.remote_addr,
                         details={"type": type_code,
                                  "before": {f: old[f] for f in changed},
                                  "after": {f: new[f] for f in changed}})
    return jsonify(new)
