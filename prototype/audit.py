import hashlib
import json

from db import now_iso

_FIELDS = ("event_type", "outcome", "user_id", "username_attempted",
           "account_id", "tx_id", "ip_address", "details", "created_at")


def _hash(prev, e):
    payload = "|".join(str(e.get(k) or "") for k in _FIELDS)
    return hashlib.sha256(f"{prev}|{payload}".encode()).hexdigest()


def record(conn, event_type, outcome="SUCCESS", user_id=None, username_attempted=None,
           account_id=None, tx_id=None, ip=None, details=None):
    """Add one audit row. Call it inside the same transaction() as the change."""
    last = conn.execute(
        "SELECT entry_hash FROM audit_logs ORDER BY audit_id DESC LIMIT 1").fetchone()
    prev = last["entry_hash"] if last else "GENESIS"
    e = {
        "event_type": event_type, "outcome": outcome, "user_id": user_id,
        "username_attempted": username_attempted, "account_id": account_id,
        "tx_id": tx_id, "ip_address": ip,
        "details": json.dumps(details) if isinstance(details, dict) else details,
        "created_at": now_iso(),
    }
    conn.execute(
        """INSERT INTO audit_logs (event_type, outcome, user_id, username_attempted,
           account_id, tx_id, ip_address, details, prev_hash, entry_hash, created_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (e["event_type"], e["outcome"], e["user_id"], e["username_attempted"],
         e["account_id"], e["tx_id"], e["ip_address"], e["details"],
         prev, _hash(prev, e), e["created_at"]))


def verify_chain(conn):
    """Recompute every hash. Returns {"valid": True, "entries": n}
    or {"valid": False, "broken_at_audit_id": id}."""
    rows = conn.execute("SELECT * FROM audit_logs ORDER BY audit_id ASC").fetchall()
    prev = "GENESIS"
    for row in rows:
        e = {k: row[k] for k in _FIELDS}
        if row["prev_hash"] != prev or row["entry_hash"] != _hash(prev, e):
            return {"valid": False, "broken_at_audit_id": row["audit_id"]}
        prev = row["entry_hash"]
    return {"valid": True, "entries": len(rows)}
