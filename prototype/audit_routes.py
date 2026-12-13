from flask import Blueprint, jsonify, request

from audit import verify_chain
from auth import require_auth
from db import get_db
from errors import ApiError

audit_bp = Blueprint("audit", __name__)


def _int_arg(name, default, minimum=1, maximum=None):
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ApiError(400, "ERR_VALIDATION", f"{name} must be a whole number.")
    if value < minimum:
        raise ApiError(400, "ERR_VALIDATION", f"{name} must be at least {minimum}.")
    if maximum is not None:
        value = min(value, maximum)
    return value


@audit_bp.get("/audit/logs")
@require_auth("AUDITOR")
def audit_logs():
    page = _int_arg("page", 1)
    page_size = _int_arg("page_size", 20, maximum=100)

    where, params = [], []
    date_from = request.args.get("from")
    date_to = request.args.get("to")
    if date_from:
        where.append("created_at >= ?")
        params.append(date_from)
    if date_to:
        if len(date_to) == 10:           # a date only, e.g. 2026-12-13
            date_to += "T23:59:59.999Z"
        where.append("created_at <= ?")
        params.append(date_to)
    for field in ("tx_id", "event_type", "outcome"):
        value = request.args.get(field)
        if value:
            where.append(f"{field} = ?")
            params.append(value)
    clause = ("WHERE " + " AND ".join(where)) if where else ""

    conn = get_db()
    try:
        total = conn.execute(
            f"SELECT COUNT(*) AS n FROM audit_logs {clause}", params).fetchone()["n"]
        rows = conn.execute(
            f"SELECT * FROM audit_logs {clause} ORDER BY audit_id DESC LIMIT ? OFFSET ?",
            params + [page_size, (page - 1) * page_size]).fetchall()
    finally:
        conn.close()

    return jsonify({"items": [dict(r) for r in rows],
                    "page": page, "page_size": page_size, "total": total})


@audit_bp.get("/audit/verify")
@require_auth("AUDITOR")
def audit_verify():
    conn = get_db()
    try:
        return jsonify(verify_chain(conn))
    finally:
        conn.close()
