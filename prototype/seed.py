"""Demo data for the prototype database (team rules, sections 10 and 12).

seed(conn) inserts the demo data ONLY if the users table is empty, so it is
safe to call on every start.  Money is stored as whole cents (INTEGER).
"""
import pyotp

from db import new_id, now_iso, transaction

# (type_code, display_name, default_overdraft_cents, min_balance_cents, annual_interest_bp)
ACCOUNT_TYPES = [
    ("CURRENT", "Current Account", 50000, 0, 0),
    ("SAVINGS", "Savings Account", 0, 10000, 250),  # 250 bp = 2.50 % a year
]

# (username, full_name, email, phone, password, role)
DEMO_USERS = [
    ("customer",  "Demo Customer",       "customer@example.com",  "+964 750 000 0001", "Customer2026!", "CUSTOMER"),
    ("customer2", "Demo Customer Two",   "customer2@example.com", "+964 750 000 0002", "Customer2026!", "CUSTOMER"),
    ("admin",     "Bank Administrator",  "admin@example.com",     "+964 750 000 0003", "Admin2026!",    "BANK_ADMIN"),
    ("auditor",   "Bank Auditor",        "auditor@example.com",   "+964 750 000 0004", "Auditor2026!",  "AUDITOR"),
]

# (owner username, account_number, type_code, balance_cents, overdraft_limit_cents)
DEMO_ACCOUNTS = [
    ("customer",  "1000000001", "CURRENT",  20000, 50000),   # USD 200.00
    ("customer",  "2000000001", "SAVINGS", 150000,     0),   # USD 1,500.00
    ("customer2", "1000000002", "CURRENT",  50000, 50000),   # USD 500.00
]


def _users_is_empty(conn):
    return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def seed(conn):
    """Insert the demo data if the users table is empty. Returns True if it seeded."""
    if not _users_is_empty(conn):
        return False

    # Imported here (not at the top) so that db.py / seed.py never create an import cycle with auth.py.
    from auth import hash_password

    # BCrypt (cost 12) is slow on purpose, so hash BEFORE taking the database write lock.
    hashes = {u[0]: hash_password(u[4]) for u in DEMO_USERS}

    with transaction(conn):
        # Re-check inside the transaction: another process may have seeded in the meantime.
        if not _users_is_empty(conn):
            return False

        for type_code, display_name, overdraft, minimum, interest_bp in ACCOUNT_TYPES:
            conn.execute(
                "INSERT INTO account_types (type_code, display_name, default_overdraft_cents, "
                "min_balance_cents, annual_interest_bp) VALUES (?, ?, ?, ?, ?)",
                (type_code, display_name, overdraft, minimum, interest_bp),
            )

        user_ids = {}
        for username, full_name, email, phone, _password, role in DEMO_USERS:
            user_id = new_id()
            user_ids[username] = user_id
            conn.execute(
                "INSERT INTO users (user_id, username, full_name, email, phone, password_hash, "
                "mfa_secret, mfa_enrolled, role, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, 'ACTIVE', ?)",
                (user_id, username, full_name, email, phone, hashes[username],
                 pyotp.random_base32(), role, now_iso()),
            )

        for owner, number, type_code, balance, overdraft in DEMO_ACCOUNTS:
            conn.execute(
                "INSERT INTO accounts (account_id, account_number, user_id, type_code, balance_cents, "
                "overdraft_limit_cents, currency, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, 'USD', 'ACTIVE', ?)",
                (new_id(), number, user_ids[owner], type_code, balance, overdraft, now_iso()),
            )
    return True
