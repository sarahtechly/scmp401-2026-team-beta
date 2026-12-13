import secrets

from flask import Blueprint, request, jsonify, g, current_app
from db import get_db, transaction, now_iso, new_id
from errors import ApiError
from money import to_cents, to_amount
from auth import require_auth
import audit

bank_bp = Blueprint("bank", __name__)

TX_TYPES = {"DEPOSIT", "WITHDRAWAL", "TRANSFER", "INTEREST"}
TX_STATUSES = {"PENDING", "COMPLETED", "FAILED"}


# ---------------------------------------------------------------- helpers

def floor_cents(account, account_type):
    if account["type_code"] == "CURRENT":
        return -account["overdraft_limit_cents"]      # -50000 = -500.00
    return account_type["min_balance_cents"]          # 10000 = +100.00


def _json_body():
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "ERR_VALIDATION", "Request body must be a JSON object.")
    return body


def _required_str(body, field):
    value = body.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ApiError(400, "ERR_VALIDATION", f"'{field}' is required.", {"field": field})
    return value.strip()


def _optional_description(body):
    value = body.get("description")
    if value is None or value == "":
        return None
    if not isinstance(value, str) or len(value.strip()) > 200:
        raise ApiError(400, "ERR_VALIDATION", "'description' must be text of at most 200 characters.",
                       {"field": "description"})
    return value.strip() or None


def _int_arg(raw, name, default, minimum, maximum):
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ApiError(400, "ERR_VALIDATION", f"'{name}' must be a whole number.", {"field": name})
    if not minimum <= value <= maximum:
        raise ApiError(400, "ERR_VALIDATION", f"'{name}' must be between {minimum} and {maximum}.", {"field": name})
    return value


def _own_account(conn, account_id):
    """Account row (with its type's limits) that must belong to the caller."""
    acc = conn.execute("""SELECT a.*, t.min_balance_cents, t.annual_interest_bp
                          FROM accounts a JOIN account_types t ON t.type_code = a.type_code
                          WHERE a.account_id = ?""", (account_id,)).fetchone()
    if acc is None:
        raise ApiError(404, "ERR_NOT_FOUND", "Account was not found.")
    if acc["user_id"] != g.user["user_id"]:
        raise ApiError(403, "ERR_FORBIDDEN", "Not your account.")
    return acc


def _require_active(*accounts):
    if any(a["status"] != "ACTIVE" for a in accounts):
        raise ApiError(409, "ERR_ACCOUNT_INACTIVE", "The account is frozen or closed.")


def _available(account, account_type):
    return max(0, account["balance_cents"] - floor_cents(account, account_type))


def account_json(acc):
    """acc = accounts row joined with min_balance_cents and annual_interest_bp."""
    floor = floor_cents(acc, acc)
    bp = acc["annual_interest_bp"]
    return {"account_id": acc["account_id"],
            "account_number": acc["account_number"],
            "type": acc["type_code"],
            "status": acc["status"],
            "balance": to_amount(acc["balance_cents"]),
            "overdraft_limit": to_amount(acc["overdraft_limit_cents"]),
            "minimum_balance": to_amount(acc["min_balance_cents"]),
            "floor": to_amount(floor),
            "available": to_amount(max(0, acc["balance_cents"] - floor)),
            "interest_rate": f"{bp // 100}.{bp % 100:02d}"}     # percent per year, e.g. "2.50"


# ---------------------------------------------------------------- receipts

_TX_SELECT = """SELECT l.*, s.account_number AS src_no, s.type_code AS src_type, s.user_id AS src_user,
                       t.account_number AS dst_no, t.user_id AS dst_user
                FROM ledger_transactions l
                LEFT JOIN accounts s ON s.account_id = l.source_account_id
                LEFT JOIN accounts t ON t.account_id = l.target_account_id"""
_TX_JOINS = """FROM ledger_transactions l
               LEFT JOIN accounts s ON s.account_id = l.source_account_id
               LEFT JOIN accounts t ON t.account_id = l.target_account_id"""


def _tx_dict(r, viewer_id=None):
    """Receipt JSON. With a viewer, balances of accounts that belong to somebody else are hidden."""
    money = lambda c: None if c is None else to_amount(c)
    sees_src = viewer_id is None or r["src_user"] == viewer_id
    sees_dst = viewer_id is None or r["dst_user"] == viewer_id
    src_after = r["source_balance_after_cents"] if sees_src else None
    dst_after = r["target_balance_after_cents"] if sees_dst else None
    return {"tx_id": r["tx_id"], "type": r["tx_type"], "status": r["status"], "amount": to_amount(r["amount_cents"]),
            "source_account_number": r["src_no"], "target_account_number": r["dst_no"],
            "source_balance_after": money(src_after),
            "target_balance_after": money(dst_after),
            "overdraft_used": r["src_type"] == "CURRENT" and (src_after or 0) < 0,
            "created_at": r["created_at"]}


def receipt(conn, tx_id, viewer_id=None):
    r = conn.execute(_TX_SELECT + " WHERE l.tx_id = ?", (tx_id,)).fetchone()
    return _tx_dict(r, viewer_id)


# ---------------------------------------------------------------- accounts

@bank_bp.get("/accounts/me")
@require_auth("CUSTOMER")
def accounts_me():
    conn = get_db()
    rows = conn.execute("""SELECT a.*, t.min_balance_cents, t.annual_interest_bp
                           FROM accounts a JOIN account_types t ON t.type_code = a.type_code
                           WHERE a.user_id = ? ORDER BY a.created_at, a.account_number""",
                        (g.user["user_id"],)).fetchall()
    return jsonify(accounts=[account_json(r) for r in rows])


@bank_bp.post("/accounts")
@require_auth("CUSTOMER")
def open_account():
    body = _json_body()
    type_code = body.get("type")
    if type_code not in ("CURRENT", "SAVINGS"):
        raise ApiError(400, "ERR_VALIDATION", "Type must be CURRENT or SAVINGS.", {"field": "type"})
    conn = get_db()
    with transaction(conn):
        acc_type = conn.execute("SELECT * FROM account_types WHERE type_code = ?", (type_code,)).fetchone()
        prefix = "1" if type_code == "CURRENT" else "2"
        while True:
            number = prefix + f"{secrets.randbelow(10 ** 9):09d}"           # 10 digits
            if conn.execute("SELECT 1 FROM accounts WHERE account_number = ?", (number,)).fetchone() is None:
                break
        account_id = new_id()
        conn.execute("""INSERT INTO accounts (account_id, account_number, user_id, type_code, balance_cents,
                        overdraft_limit_cents, currency, status, created_at)
                        VALUES (?, ?, ?, ?, 0, ?, 'USD', 'ACTIVE', ?)""",
                     (account_id, number, g.user["user_id"], type_code,
                      acc_type["default_overdraft_cents"], now_iso()))
        audit.record(conn, "ACCOUNT_OPENED", user_id=g.user["user_id"], account_id=account_id,
                     ip=request.remote_addr, details={"type": type_code, "account_number": number})
    row = _own_account(conn, account_id)
    return jsonify(account_json(row)), 201


# ---------------------------------------------------------------- deposit / withdraw

@bank_bp.post("/transactions/deposit")
@require_auth("CUSTOMER")
def deposit():
    body = _json_body()
    cents = to_cents(body.get("amount"))
    account_id = _required_str(body, "account_id")
    conn = get_db()
    with transaction(conn):
        acc = _own_account(conn, account_id)
        _require_active(acc)
        new_bal = acc["balance_cents"] + cents
        conn.execute("UPDATE accounts SET balance_cents = ? WHERE account_id = ?", (new_bal, acc["account_id"]))
        tx_id = new_id()
        conn.execute("""INSERT INTO ledger_transactions (tx_id, tx_type, status, source_account_id, target_account_id,
                        amount_cents, source_balance_after_cents, target_balance_after_cents, initiated_by, created_at)
                        VALUES (?, 'DEPOSIT', 'COMPLETED', NULL, ?, ?, NULL, ?, ?, ?)""",
                     (tx_id, acc["account_id"], cents, new_bal, g.user["user_id"], now_iso()))
        audit.record(conn, "DEPOSIT", user_id=g.user["user_id"], account_id=acc["account_id"], tx_id=tx_id,
                     ip=request.remote_addr, details={"amount": to_amount(cents)})
    return jsonify(receipt(conn, tx_id, g.user["user_id"])), 201


@bank_bp.post("/transactions/withdraw")
@require_auth("CUSTOMER")
def withdraw():
    body = _json_body()
    cents = to_cents(body.get("amount"))
    account_id = _required_str(body, "account_id")
    conn = get_db()
    with transaction(conn):
        acc = _own_account(conn, account_id)          # joined row: also carries min_balance_cents
        _require_active(acc)
        floor = floor_cents(acc, acc)
        new_bal = acc["balance_cents"] - cents
        if new_bal < floor:
            raise ApiError(409, "ERR_INSUFFICIENT_FUNDS", "This would take the balance below the permitted floor.",
                           {"available": to_amount(_available(acc, acc))})
        conn.execute("UPDATE accounts SET balance_cents = ? WHERE account_id = ?", (new_bal, acc["account_id"]))
        tx_id = new_id()
        conn.execute("""INSERT INTO ledger_transactions (tx_id, tx_type, status, source_account_id, target_account_id,
                        amount_cents, source_balance_after_cents, target_balance_after_cents, initiated_by, created_at)
                        VALUES (?, 'WITHDRAWAL', 'COMPLETED', ?, NULL, ?, ?, NULL, ?, ?)""",
                     (tx_id, acc["account_id"], cents, new_bal, g.user["user_id"], now_iso()))
        audit.record(conn, "WITHDRAWAL", user_id=g.user["user_id"], account_id=acc["account_id"], tx_id=tx_id,
                     ip=request.remote_addr, details={"amount": to_amount(cents)})
    return jsonify(receipt(conn, tx_id, g.user["user_id"])), 201

# ---------------------------------------------------------------- transfer

def _log_failed_transfer(conn, src, dst, cents, description, code):
    """Bonus: keep a FAILED ledger row + audit entry. Runs AFTER the rollback, in its own small transaction."""
    try:
        with transaction(conn):
            tx_id = new_id()
            conn.execute("""INSERT INTO ledger_transactions (tx_id, tx_type, status, source_account_id, target_account_id,
                            amount_cents, description, failure_code, initiated_by, created_at)
                            VALUES (?, 'TRANSFER', 'FAILED', ?, ?, ?, ?, ?, ?, ?)""",
                         (tx_id, src["account_id"], dst["account_id"], cents, description, code,
                          g.user["user_id"], now_iso()))
            audit.record(conn, "TRANSFER", outcome="FAILURE", user_id=g.user["user_id"],
                         account_id=src["account_id"], tx_id=tx_id, ip=request.remote_addr,
                         details={"amount": to_amount(cents), "to": dst["account_number"], "reason": code})
    except Exception:                      # never hide the real error from the customer
        current_app.logger.exception("Could not record the failed transfer")


@bank_bp.post("/transfers")
@require_auth("CUSTOMER")
def transfer():
    body = _json_body()
    cents = to_cents(body.get("amount"))
    source_id = _required_str(body, "source_account_id")
    target_number = _required_str(body, "target_account_number")
    description = _optional_description(body)
    conn = get_db()
    src = dst = None
    try:
        with transaction(conn):                                    # BEGIN IMMEDIATE = locks the rows
            src = conn.execute("SELECT * FROM accounts WHERE account_id = ?", (source_id,)).fetchone()
            if src is None: raise ApiError(404, "ERR_NOT_FOUND", "Account was not found.")
            if src["user_id"] != g.user["user_id"]: raise ApiError(403, "ERR_FORBIDDEN", "Not your account.")
            dst = conn.execute("SELECT * FROM accounts WHERE account_number = ?", (target_number,)).fetchone()
            if dst is None: raise ApiError(404, "ERR_NOT_FOUND", "Target account was not found.")
            if dst["account_id"] == src["account_id"]: raise ApiError(400, "ERR_SAME_ACCOUNT", "Choose a different account.")
            if src["status"] != "ACTIVE" or dst["status"] != "ACTIVE":
                raise ApiError(409, "ERR_ACCOUNT_INACTIVE", "The account is frozen or closed.")
            acc_type = conn.execute("SELECT * FROM account_types WHERE type_code = ?", (src["type_code"],)).fetchone()
            new_src = src["balance_cents"] - cents
            if new_src < floor_cents(src, acc_type):
                raise ApiError(409, "ERR_INSUFFICIENT_FUNDS", "This would take the balance below the permitted floor.",
                               {"available": to_amount(_available(src, acc_type))})
            new_dst = dst["balance_cents"] + cents
            conn.execute("UPDATE accounts SET balance_cents = ? WHERE account_id = ?", (new_src, src["account_id"]))
            conn.execute("UPDATE accounts SET balance_cents = ? WHERE account_id = ?", (new_dst, dst["account_id"]))
            tx_id = new_id()
            conn.execute("""INSERT INTO ledger_transactions (tx_id, tx_type, status, source_account_id, target_account_id,
                            amount_cents, source_balance_after_cents, target_balance_after_cents, description, initiated_by, created_at)
                            VALUES (?, 'TRANSFER', 'COMPLETED', ?, ?, ?, ?, ?, ?, ?, ?)""",
                         (tx_id, src["account_id"], dst["account_id"], cents, new_src, new_dst,
                          description, g.user["user_id"], now_iso()))
            audit.record(conn, "TRANSFER", user_id=g.user["user_id"], account_id=src["account_id"], tx_id=tx_id,
                         ip=request.remote_addr, details={"amount": to_amount(cents), "to": dst["account_number"]})
    except ApiError as e:
        if e.code == "ERR_INSUFFICIENT_FUNDS" and src is not None and dst is not None:
            _log_failed_transfer(conn, src, dst, cents, description, e.code)
        raise
    return jsonify(receipt(conn, tx_id, g.user["user_id"])), 201
# ---------------------------------------------------------------- history

@bank_bp.get("/transactions/history")
@require_auth("CUSTOMER")
def history():
    uid = g.user["user_id"]
    args = request.args
    page = _int_arg(args.get("page"), "page", 1, 1, 1_000_000)
    page_size = _int_arg(args.get("page_size"), "page_size", 10, 1, 100)

    # my own transactions; failed attempts of other people towards my account stay private
    clauses = ["(s.user_id = ? OR (t.user_id = ? AND l.status <> 'FAILED'))"]
    params = [uid, uid]

    conn = get_db()
    account_id = (args.get("account_id") or "").strip()
    if account_id:
        acc = conn.execute("SELECT user_id FROM accounts WHERE account_id = ?", (account_id,)).fetchone()
        if acc is None: raise ApiError(404, "ERR_NOT_FOUND", "Account was not found.")
        if acc["user_id"] != uid: raise ApiError(403, "ERR_FORBIDDEN", "Not your account.")
        clauses.append("(l.source_account_id = ? OR l.target_account_id = ?)")
        params += [account_id, account_id]

    tx_type = (args.get("type") or "").strip().upper()
    if tx_type == "WITHDRAW":
        tx_type = "WITHDRAWAL"
    if tx_type:
        if tx_type not in TX_TYPES:
            raise ApiError(400, "ERR_VALIDATION", "Unknown transaction type.", {"field": "type"})
        clauses.append("l.tx_type = ?")
        params.append(tx_type)

    status = (args.get("status") or "").strip().upper()
    if status:
        if status not in TX_STATUSES:
            raise ApiError(400, "ERR_VALIDATION", "Unknown status.", {"field": "status"})
        clauses.append("l.status = ?")
        params.append(status)

    where = " WHERE " + " AND ".join(clauses)
    total = conn.execute("SELECT COUNT(*) AS n " + _TX_JOINS + where, params).fetchone()["n"]
    rows = conn.execute(_TX_SELECT + where + " ORDER BY l.created_at DESC, l.rowid DESC LIMIT ? OFFSET ?",
                        params + [page_size, (page - 1) * page_size]).fetchall()
    items = [{**_tx_dict(r, uid), "description": r["description"], "failure_code": r["failure_code"]} for r in rows]
    return jsonify(items=items, page=page, page_size=page_size, total=total)


