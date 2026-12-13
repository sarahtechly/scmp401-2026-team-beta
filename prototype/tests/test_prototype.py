import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

from conftest import sign_in

API = "/api/v1"


def accounts(client, h):
    r = client.get(f"{API}/accounts/me", headers=h)
    assert r.status_code == 200
    return {a["type"]: a for a in r.get_json()["accounts"]}


def withdraw(client, h, account_id, amount):
    return client.post(f"{API}/transactions/withdraw", headers=h,
                       json={"account_id": account_id, "amount": amount})


def deposit(client, h, account_id, amount):
    return client.post(f"{API}/transactions/deposit", headers=h,
                       json={"account_id": account_id, "amount": amount})


def test_overdraft_flow(client):
    h = sign_in(client)
    cur = accounts(client, h)["CURRENT"]
    r = withdraw(client, h, cur["account_id"], "600.00")          # 200 - 600
    assert r.status_code == 201
    assert r.get_json()["source_balance_after"] == "-400.00"
    assert r.get_json()["overdraft_used"] is True

    r = withdraw(client, h, cur["account_id"], "100.01")          # would pass -500
    assert r.status_code == 409
    assert r.get_json()["error"]["code"] == "ERR_INSUFFICIENT_FUNDS"
    assert accounts(client, h)["CURRENT"]["balance"] == "-400.00"

    r = withdraw(client, h, cur["account_id"], "100.00")          # exactly -500
    assert r.status_code == 201
    assert accounts(client, h)["CURRENT"]["balance"] == "-500.00"


def test_savings_minimum_balance(client):
    h = sign_in(client)
    sav = accounts(client, h)["SAVINGS"]
    r = withdraw(client, h, sav["account_id"], "1450.00")         # leaves 50.00
    assert r.status_code == 409
    r = withdraw(client, h, sav["account_id"], "1400.00")         # leaves exactly 100.00
    assert r.status_code == 201


@pytest.mark.parametrize("amount", ["0", "-5", "abc", "10.999"])
def test_invalid_amounts(client, amount):
    h = sign_in(client)
    cur = accounts(client, h)["CURRENT"]
    r = deposit(client, h, cur["account_id"], amount)
    assert r.status_code == 400
    assert r.get_json()["error"]["code"] == "ERR_INVALID_AMOUNT"


def test_concurrent_transfers(app, client):
    h = sign_in(client)
    sav = accounts(client, h)["SAVINGS"]
    assert withdraw(client, h, sav["account_id"], "250.00").status_code == 201  # now 1250.00

    def one_transfer(_):
        c = app.test_client()
        return c.post(f"{API}/transfers", headers=h, json={
            "source_account_id": sav["account_id"],
            "target_account_number": "1000000002",
            "amount": "100.00",
            "description": "concurrency test"})

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(one_transfer, range(20)))

    ok = [r for r in results if r.status_code == 201]
    failed = [r for r in results if r.status_code == 409]
    assert len(ok) == 11
    assert len(failed) == 9
    assert all(r.get_json()["error"]["code"] == "ERR_INSUFFICIENT_FUNDS" for r in failed)
    assert accounts(client, h)["SAVINGS"]["balance"] == "150.00"


def test_transfer_writes_one_ledger_row(client):
    from db import get_db
    h = sign_in(client)
    accs = accounts(client, h)
    r = client.post(f"{API}/transfers", headers=h, json={
        "source_account_id": accs["CURRENT"]["account_id"],
        "target_account_number": accs["SAVINGS"]["account_number"],
        "amount": "50.00", "description": "ledger test"})
    assert r.status_code == 201
    after = accounts(client, h)
    assert after["CURRENT"]["balance"] == "150.00"
    assert after["SAVINGS"]["balance"] == "1550.00"
    conn = get_db()
    n = conn.execute(
        "SELECT COUNT(*) AS n FROM ledger_transactions WHERE tx_type = 'TRANSFER'").fetchone()["n"]
    conn.close()
    assert n == 1


def test_ledger_is_append_only(client):
    from db import get_db
    h = sign_in(client)
    cur = accounts(client, h)["CURRENT"]
    assert deposit(client, h, cur["account_id"], "10.00").status_code == 201
    conn = get_db()
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("UPDATE ledger_transactions SET amount_cents = 1")
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("DELETE FROM ledger_transactions")
    conn.close()


def test_lockout_after_three_failures(client):
    bad = {"username": "customer2", "password": "wrong-password"}
    for _ in range(2):
        r = client.post(f"{API}/auth/login", json=bad)
        assert r.status_code == 401
    r = client.post(f"{API}/auth/login", json=bad)
    assert r.get_json()["error"]["code"] == "ERR_ACCOUNT_LOCKED"
    r = client.post(f"{API}/auth/login",
                    json={"username": "customer2", "password": "Customer2026!"})
    assert r.get_json()["error"]["code"] == "ERR_ACCOUNT_LOCKED"


def test_wrong_mfa_code(client):
    r = client.post(f"{API}/auth/login",
                    json={"username": "customer", "password": "Customer2026!"})
    r = client.post(f"{API}/auth/mfa/verify",
                    json={"mfa_token": r.get_json()["mfa_token"], "code": "000000"})
    assert r.status_code == 401
    assert r.get_json()["error"]["code"] == "ERR_INVALID_MFA"


def test_no_token_is_refused(client):
    assert client.get(f"{API}/accounts/me").status_code == 401


def test_roles_are_enforced(client):
    h = sign_in(client)
    assert client.get(f"{API}/admin/customers", headers=h).status_code == 403
    ha = sign_in(client, "admin", "Admin2026!")
    assert client.get(f"{API}/audit/logs", headers=ha).status_code == 403


def test_frozen_account_refuses_deposit(client):
    hc = sign_in(client)
    cur = accounts(client, hc)["CURRENT"]
    ha = sign_in(client, "admin", "Admin2026!")
    r = client.post(f"{API}/admin/accounts/{cur['account_id']}/freeze",
                                    headers=ha, json={"reason": "testing"})
    assert r.status_code == 200
    r = deposit(client, hc, cur["account_id"], "10.00")
    assert r.status_code == 409
    assert r.get_json()["error"]["code"] == "ERR_ACCOUNT_INACTIVE"


def test_admin_cannot_set_overdraft_above_500(client):
    ha = sign_in(client, "admin", "Admin2026!")
    r = client.put(f"{API}/admin/parameters/CURRENT", headers=ha,
                   json={"default_overdraft": "600.00"})
    assert r.status_code == 400


def test_audit_chain_detects_tampering(client):
    from audit import record, verify_chain
    from db import get_db
    conn = get_db()
    for i in range(3):
        record(conn, "TEST_EVENT", details={"n": i})
    conn.commit()
    assert verify_chain(conn)["valid"] is True
    conn.execute("DROP TRIGGER trg_audit_no_update")
    conn.execute("UPDATE audit_logs SET details = 'tampered' WHERE audit_id = 2")
    conn.commit()
    result = verify_chain(conn)
    conn.close()
    assert result == {"valid": False, "broken_at_audit_id": 2}
