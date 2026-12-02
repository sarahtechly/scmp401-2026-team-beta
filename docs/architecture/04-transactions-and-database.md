# 4. Atomic Transactions & Database Security

![Withdrawal sequence](04-withdrawal-sequence.png)

Editable source: [`04-withdrawal-sequence.puml`](04-withdrawal-sequence.puml)

## How a withdrawal works

1. The customer enters an amount **A** and clicks **Withdraw** in the Web Client.
2. The Web Client sends the request to the API Gateway over HTTPS (TLS 1.3).
3. The API Gateway checks the rate limit, then forwards the request to the Transactions service.
4. Transactions asks Authentication to check that the customer's session is valid.
5. Transactions tells the SQL Database to **BEGIN** a transaction.
6. Transactions **locks the account row** with `SELECT ... FOR UPDATE`, so nobody else can change this balance at the same time.
7. Transactions asks Accounts for the account type and its floor.
8. Transactions checks whether `balance - A >= floor`.
9. **If yes:** it updates the balance, inserts the ledger record, Audit records the event, and then Transactions sends **COMMIT**. The customer gets the new balance.
10. **If no:** it sends **ROLLBACK** and returns `ERR_INSUFFICIENT_FUNDS`.
11. **If any error happens** during steps 5–9 (for example the ledger insert fails): it sends **ROLLBACK**, nothing is changed, and an error is returned.

Balance update, ledger record and audit entry all happen inside the **same** database transaction (see the pattern rationale in `01-pattern-rationale.md`).

## Overdraft and minimum balance check

The rule is: **balance − A ≥ floor**. The floor depends on the account type:

| Account type | Floor | Meaning |
|---|---|---|
| Current Account | −500 | The account may go overdrawn by up to 500 |
| Savings Account | +100 | The account must always keep at least 100 |

Examples:

- Current account, balance 200, withdraw 600: 200 − 600 = −400 ≥ −500 → **allowed**.
- Current account, balance 200, withdraw 800: 200 − 800 = −600 < −500 → **rejected**.
- Savings account, balance 300, withdraw 200: 300 − 200 = 100 ≥ 100 → **allowed**.
- Savings account, balance 300, withdraw 250: 300 − 250 = 50 < 100 → **rejected**.

## ACID guarantees

| Property | Meaning | How we achieve it | Example |
|---|---|---|---|
| Atomicity | All steps happen, or none | `BEGIN ... COMMIT / ROLLBACK` | If the ledger insert fails, the balance update is undone too |
| Consistency | Balance never goes below its floor | The check runs inside the transaction | A Savings account can never drop below 100 |
| Isolation | Two withdrawals at the same time can't both pass | The account row is locked (`FOR UPDATE`) | Two 300 withdrawals on a 400 balance: the second waits, then sees the new balance and is rejected |
| Durability | After COMMIT, the result is never lost | Database write-ahead log and standby replica | After the customer sees "success", a power cut does not remove the withdrawal |

## Rollback cases

| Case | What happens | What the customer sees |
|---|---|---|
| Insufficient funds (`balance − A < floor`) | ROLLBACK, lock released, nothing written | "Insufficient funds" (`ERR_INSUFFICIENT_FUNDS`) |
| Error during balance update | ROLLBACK, nothing changed | "Something went wrong, no money was taken" |
| Error during ledger insert or audit | ROLLBACK, the balance update is undone as well | "Something went wrong, no money was taken" |
| Server crashes halfway | The transaction was never committed, so the database undoes it when it restarts | The customer can safely try again |

In every rollback case the balance, ledger and audit log stay exactly as they were before the request.

## Database encryption (AES-256)

- **Data at rest:** all data on disk is encrypted with **AES-256**.
- **Backups:** backups are encrypted with AES-256 too.
- **Key management:** encryption keys are kept in a separate key management service, never inside the database or in the source code.
- **Data in transit:** traffic from the client to the API Gateway uses HTTPS (TLS 1.3).
- **Network isolation:** only the application can connect to the database. It is not reachable from the internet.
