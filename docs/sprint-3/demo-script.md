# Demo Script (10-minute defense)

## Timing

| Time | Who | What they show |
|---|---|---|
| 0:00-3:00 | Sara + Haima | Information architecture map, user flows, wireframes, WCAG choices |
| 3:00-6:00 | Hazhan + Rako | ERD and 3NF, the CHECK constraint, the transfer SQL with `FOR UPDATE` |
| 6:00-10:00 | Larin + Raz (+ Aryan) | Live demo, then the API contract and questions |

## Live demo steps (6:00-10:00)

1. Open http://localhost:5000 and sign in as `customer` (password `Customer2026!`).
2. Enter the MFA code `123456`. The dashboard shows the Current account (USD 200.00) and the Savings account (USD 1,500.00).
3. Transfer USD 600.00 from Current to Savings. The Current balance becomes -400.00, so the overdraft warning appears. Confirm it and show the receipt (`overdraft_used: true`).
4. Transfer USD 800.00 from Current. The result is `ERR_INSUFFICIENT_FUNDS` (the lowest allowed balance is -500.00). Show the error modal.
5. Open History and filter by type and status.
6. Sign out. Sign in as `admin` (`Admin2026!`, code `123456`). Freeze an account and enter a reason.
7. Sign out. Sign in as `auditor` (`Auditor2026!`, code `123456`). Filter the audit log by `ACCOUNT_FROZEN`.
8. Click **Verify integrity**. The result is `valid: true`.
9. Show the API contract (OpenAPI file) and answer questions.

## Likely questions and short answers

**What happens with two transfers at the same time?**
The database transaction locks the account row, so the second transfer waits and then sees the new balance. Only transfers that keep the balance above the floor succeed. Our test sends 20 transfers of USD 100 at once and exactly 11 succeed.

**What if the server crashes in the middle of a transfer?**
The transaction was never committed, so the database undoes it. The balance, the ledger and the audit entry all stay unchanged.

**Why can't the admin read the audit logs?**
Separation of duties. If an admin could read or change logs, they could hide their own actions. Only the Auditor role can read them, and nobody can change them.

**Why cents (integers) or DECIMAL and not float?**
Floats cannot store values like 0.10 exactly, so rounding errors appear in money. We store whole cents as integers in SQLite and use DECIMAL(15,2) in the production design.

**Where is event-driven messaging used?**
Only for notifications (email/SMS). Money always uses one synchronous database transaction.

**How can you tell the audit log was changed?**
Each entry stores the hash of the previous entry. If an old entry is edited, the chain breaks and the verify function reports the audit_id where it broke.

**What is the overdraft rule?**
A withdrawal or transfer is allowed only if `balance - amount >= floor`. The floor is -500.00 for a Current Account and +100.00 for a Savings Account. Exactly -500.00 is allowed.
