# Secure Banking Prototype (v1.0)

Team Beta, SCMP 401, Milestone 3. This is a working prototype of the Secure Web-Based Banking System (Option B: Flask + SQLite + HTML/JS).

## How to run

1. Install Python 3.11 or newer.
2. In the `prototype` folder run: `pip install -r requirements.txt`
3. Start the server: `python app.py`
4. Open http://localhost:5000

## How to reset the data

Stop the server, delete the file `bank.db`, and start the server again. The demo data is created again.

## Demo accounts (test values only)

| Role | User ID | Password | MFA test code |
|---|---|---|---|
| Customer | `customer` | `Customer2026!` | `123456` |
| Customer 2 | `customer2` | `Customer2026!` | `123456` |
| Bank Administrator | `admin` | `Admin2026!` | `123456` |
| Auditor | `auditor` | `Auditor2026!` | `123456` |

Customer accounts: Current `1000000001` = USD 200.00, Savings `2000000001` = USD 1,500.00.
Customer 2: Current `1000000002` = USD 500.00.

## Business rules

- Current Account: overdraft up to USD 500.00 (lowest balance -500.00).
- Savings Account: minimum balance USD 100.00.
- Transfer allowed only if `balance - amount >= floor`.
- Money is stored as whole cents (integers) and sent in JSON as strings with 2 decimals.

## How to run the tests

In the `prototype` folder run: `pytest -v`

Each test run uses a temporary database, so `bank.db` is never touched.

Result: (paste the passing `pytest -v` output here after the final run)

## Map of the files

| File | Module | Owner |
|---|---|---|
| `app.py`, `errors.py`, `money.py`, `bank.py` | Accounts, deposits, withdrawals, transfers | Rako |
| `db.py`, `schema.sql`, `seed.py` | Database | Hazhan |
| `auth.py`, `admin.py` | Login, BCrypt, MFA, JWT, lockout, admin | Aryan |
| `audit.py`, `audit_routes.py` | Hash-chained audit log | Raz |
| `tests/` | Automated tests | Raz |
| `static/index.html`, `static/styles.css` | Web page | Haima |
| `static/app.js` | Front-end JavaScript | Larin |

## Architecture note

Modular Monolith with layers inside each module and Hexagonal ports for the database. Event-driven messaging is used only for notifications (email/SMS), never for money.
