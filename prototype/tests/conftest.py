import os
import sys

import pytest

# make the prototype folder importable (app.py, db.py, audit.py ...)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def app(tmp_path):
    # a fresh temporary database for every test
    os.environ["BANK_DB"] = str(tmp_path / "test_bank.db")
    from app import create_app
    flask_app = create_app()
    flask_app.config["TESTING"] = True
    return flask_app


@pytest.fixture()
def client(app):
    return app.test_client()


def sign_in(client, username="customer", password="Customer2026!", code="123456"):
    """Login, then MFA verify. Returns the Authorization header."""
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.get_json()
    r = client.post("/api/v1/auth/mfa/verify",
                    json={"mfa_token": r.get_json()["mfa_token"], "code": code})
    assert r.status_code == 200, r.get_json()
    return {"Authorization": "Bearer " + r.get_json()["access_token"]}
