# ACID Properties of a Funds Transfer

**SCMP 401 – Milestone 3 – Secure Web-Based Banking System** · Author: Hazhan (Database Lead)

The script is in [`04-transfer-transaction.sql`](04-transfer-transaction.sql) (PostgreSQL). The prototype does the same in SQLite with `transaction(conn)` from `prototype/db.py`.

## 1. What a transfer does

Moving USD 300.00 from account **S** (source) to account **T** (target) needs **four writes** that must succeed or fail **together**:

1. `UPDATE` S: balance − 300.00
2. `UPDATE` T: balance + 300.00
3. `INSERT` one row into `transactions.ledger_transactions` (`TRANSFER`, `COMPLETED`)
4. `INSERT` one row into `audit.audit_logs` (event `TRANSFER`)

```
BEGIN TRANSACTION ISOLATION LEVEL READ COMMITTED;
  1. SELECT ... FROM accounts.accounts WHERE account_id IN (S, T) ORDER BY account_id FOR UPDATE;
  2. check:  both ACTIVE · S <> T · amount > 0 · balance − amount >= floor
  3. UPDATE S, UPDATE T
  4. INSERT ledger row, INSERT audit row
COMMIT;                      -- or ROLLBACK on any failed check or error
```

## 2. A, C, I, D for a transfer

### A – Atomicity ("all or nothing")
All four writes are inside **one transaction**. If the check fails, or an error happens at any point (a constraint, a crash, a lost connection), the database runs **ROLLBACK** and the balances, the ledger and the audit log stay **exactly as before**. There is never a state where S was debited but T was not credited (money lost), or where money moved with no ledger row.
*In the prototype:* `with transaction(conn): ...` runs `BEGIN IMMEDIATE`, then `COMMIT`, or `ROLLBACK` if any exception is raised.

### C – Consistency (rules always true)
The database moves only from one **valid** state to another valid state. The rules are enforced by the database itself:

| Rule | Enforced by |
|---|---|
| Never past the overdraft | `CHECK (balance + overdraft_limit >= 0.00)` on `accounts` |
| Only Current accounts have an overdraft | `CHECK (type_code = 'CURRENT' OR overdraft_limit = 0)` |
| Amount is positive | `CHECK (amount > 0)` on the ledger |
| Source ≠ target | `CHECK (source_account_id <> target_account_id)` on the ledger |
| Every ledger row has a real account and a real user | Foreign keys |
| Savings keeps at least 100.00 | Checked **inside** the transaction after locking (the CHECK cannot express it, because Savings opens at 0.00; see the data dictionary) |
| Money is neither created nor destroyed | One transfer subtracts and adds **the same** amount in the same transaction |

If any rule would be broken, the statement fails and the transaction is rolled back.

### I – Isolation (parallel transactions do not disturb each other)
Many customers use the system at the same time. We use `READ COMMITTED` together with **row locks**: `SELECT … FOR UPDATE` locks the source and target rows until COMMIT or ROLLBACK. A second transaction that wants the same rows **waits**, and then reads the **latest committed balance**. Section 3 shows why this matters.

**Lock order (no deadlock).** Always lock the two rows in the same order: `ORDER BY account_id` (smaller first). If A→B and B→A ran at the same moment and each locked its own source first, each would wait for the other forever (a **deadlock**). With the fixed order, both transactions ask for the lower `account_id` first, so one simply waits for the other and no circular wait is possible.

*In the prototype:* SQLite has no row locks. `BEGIN IMMEDIATE` takes the single write lock **before reading**, which gives the same result (one writer at a time, and the check always sees the latest data).

### D – Durability (committed means saved)
After `COMMIT` returns, the transfer survives a crash or power failure. PostgreSQL writes the change to the **write-ahead log (WAL)** and flushes it to disk before it confirms the commit (`synchronous_commit = on`, the default). SQLite does the same with its journal.
Because ledger and audit are **append-only** (triggers block UPDATE/DELETE/TRUNCATE) and the audit log is **hash-chained**, the committed history also cannot be quietly changed afterwards.

## 3. Race condition example: two $300 transfers at the same time

**Situation:** a Savings account has **USD 400.00**. The minimum balance is **100.00**, so at most **300.00** can leave. Two transfers of **300.00** start at the same moment (for example, the customer double-clicks, or uses two devices).

### Without locking (the bug)

| Step | Transfer 1 | Transfer 2 |
|---|---|---|
| 1 | reads balance = 400.00 | reads balance = 400.00 |
| 2 | check: 400 − 300 = 100 ≥ 100 → OK | check: 400 − 300 = 100 ≥ 100 → OK |
| 3 | writes S = 100.00, T + 300.00 | writes S = 100.00, T + 300.00 |

Both checks used the **same old balance (400.00)**. Result: S lost only 300.00, but T was credited **600.00**, so 300.00 was created from nothing (a "lost update"). If the updates were written as `balance = balance − 300` instead, S would end at −200.00, below the Savings minimum. Either way the bank's rule is broken.

### With `SELECT … FOR UPDATE` (our design)

| Step | Transfer 1 | Transfer 2 |
|---|---|---|
| 1 | `BEGIN`; `SELECT … FOR UPDATE` → **gets the lock**, reads 400.00 | `BEGIN`; `SELECT … FOR UPDATE` → **waits** (row is locked) |
| 2 | check: 400 − 300 = 100 ≥ 100 → OK | *(still waiting)* |
| 3 | `UPDATE` → balance = **100.00**; ledger + audit rows | *(still waiting)* |
| 4 | `COMMIT` → lock released | lock granted; PostgreSQL re-reads the row → sees **100.00** |
| 5 | | check: 100 − 300 = −200 < 100 → **rejected** |
| 6 | | `ROLLBACK`; `ERR_INSUFFICIENT_FUNDS` (HTTP 409). Balance stays 100.00 |

**Final state:** one transfer completed (300.00 moved), one rejected, Savings = **100.00**. Exactly the rule of the bank. The check and the update always see the same, current balance, because the check happens **after** the lock is taken, never before.

### Try it yourself (two terminals)

Use two `psql` sessions on the same database (replace the UUIDs by real account ids; the source must be a SAVINGS account with 400.00 owned by the user):

```sql
-- Terminal 1
BEGIN;
SELECT * FROM transactions.transfer_funds('<savings uuid>', '<target uuid>', 300.00, '<owner uuid>', 'first');
-- do NOT commit yet

-- Terminal 2  (this call now WAITS)
SELECT * FROM transactions.transfer_funds('<savings uuid>', '<target uuid>', 300.00, '<owner uuid>', 'second');

-- Terminal 1
COMMIT;
-- Terminal 2 now returns:  o_status = FAILED, o_failure_code = ERR_INSUFFICIENT_FUNDS
```

## 4. ROLLBACK in the function

`transactions.transfer_funds(source, target, amount, user)` is the same script as one PL/pgSQL function. PL/pgSQL **cannot run the `ROLLBACK` command** inside a function. Instead, **raising an exception** has the same effect: PostgreSQL undoes everything the function did. The function's `EXCEPTION WHEN OTHERS THEN RAISE;` block makes this explicit: any error (our `ERR_…` codes, a CHECK violation, a deadlock) is re-raised, and the caller's transaction is rolled back.

| Case | What the function does | Database after the call |
|---|---|---|
| Bad amount, same account, unknown account, not the owner | `RAISE EXCEPTION 'ERR_INVALID_AMOUNT'` / `'ERR_SAME_ACCOUNT'` / `'ERR_NOT_FOUND'` / `'ERR_FORBIDDEN'` | Nothing changed |
| Frozen or closed account, or below the floor | Money is **not** moved. A `FAILED` ledger row (with `failure_code`) and a `FAILURE` audit row are written. Returns `o_status = 'FAILED'` | Balances unchanged; the failed attempt is recorded |
| All checks pass | Both UPDATEs, `COMPLETED` ledger row, audit row | All changes saved together at COMMIT |
| Unexpected error | Exception re-raised | Everything rolled back |

The error codes are the team's codes (`ERR_INVALID_AMOUNT`, `ERR_SAME_ACCOUNT`, `ERR_NOT_FOUND`, `ERR_FORBIDDEN`, `ERR_ACCOUNT_INACTIVE`, `ERR_INSUFFICIENT_FUNDS`).
