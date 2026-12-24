# Requirements traceability: SRS to implementation

Links every requirement in [`SRS.md`](SRS.md) to the code that implements it and the automated test that verifies it (RTM, SRS Section 7).
The implementation is the Node.js / React application in [`../src`](../src). The tests are in [`../tests/unit`](../tests/unit).

Run the whole suite: `cd src/server && npm install && npm test` (49 tests).

Paths below are relative to `src/server/src/` unless they start with `client/`.

## 1. Coverage by requirement

| SRS | Requirement | Implemented in | Verified by | Status |
|---|---|---|---|---|
| UR-1 / SR-1.1 | BCrypt cost 12, no plaintext passwords | `services/finance.js` (`BCRYPT_COST`), `routes/auth.js` | `AuthenticationTest` · SR-1.1 | Met |
| SR-1.2 | 3 failures in 5 min lock the account for 15 min, audit entry written | `services/finance.js` (`afterFailedLogin`, `isLocked`), `routes/auth.js` (`ERR_ACCOUNT_LOCKED`, audit "Account locked…") | `AuthenticationTest` · SR-1.2 (3 tests) | Met |
| SR-1.3 | 6-digit time-based code, 30 s step, mandatory | `services/totp.js`, `middleware/index.js` (`mfa`) | `AuthenticationTest`, `MfaRbacTest` | Met |
| SR-1.4 | 30-minute session token; missing/invalid/expired is rejected | `middleware/index.js` (`setCookie`, `auth`) | `AuthenticationTest` · UR-1 protected routes | Met |
| UR-2 / SR-2.1 | Current account overdraft to −$500.00 | `services/finance.js` (`checkDebit`, `debitFilter`) | `AccountRulesTest`, `WithdrawalAtomicTest` | Met |
| SR-2.2 | Monthly interest `I = B·(r/12)`, r = 2.5 %, last day of month, once per month, ledger entry | `services/interest.js`, `services/finance.js` (`monthlyInterest`, `isLastDayOfMonth`), job in `index.js` | `AccountRulesTest` (formula, last-day, idempotent run) | Met |
| SR-2.3 | Savings floor $100.00 | `services/finance.js` | `AccountRulesTest`, `WithdrawalAtomicTest` | Met |
| SR-2.4 | New account: unique number, type current/savings, ACTIVE, balance 0.00; invalid type rejected | `routes/auth.js` (register) | `AccountCreationTest` | Met (see G3 for one account per customer) |
| UR-3 / SR-3.3 | Owner-only balance, number, type; read-only; < 1.5 s | `routes/accounts.js` (`GET /accounts/me`, looked up by session user) | `BalanceInquiryTest` | Met |
| UR-4 / SR-3.2 | Atomic deposit, ledger record, `ERR_INVALID_AMOUNT`, rollback | `routes/money.js`, `services/ledger.js` (`atomic`) | `DepositFundsTest` | Met |
| UR-5 / SR-3.1 | Atomic withdrawal, floor re-checked in the same transaction, `ERR_INSUFFICIENT_FUNDS`, rollback, concurrency safe | `routes/money.js`, `services/finance.js` (`debitFilter`) | `WithdrawalAtomicTest` (incl. 5 concurrent withdrawals) | Met |
| SR-3.4 | Immutable ledger: id, account, user, type, amount, resulting balance, timestamp | `models/Txn.js` (updates/deletes refused), `services/ledger.js` (hash chain, `verifyChain`) | `DepositFundsTest`, `WithdrawalAtomicTest` | Met |
| UC-10 | Overdraft warning when a withdrawal takes the balance below zero | `routes/money.js` (`overdraft` flag), `client/src/App.jsx` | manual (UI) | Met |

## 2. Error codes (SRS 4.1 and 4.3)

| Code | Returned when | Test |
|---|---|---|
| `ERR_INSUFFICIENT_FUNDS` | a debit would go below the floor | `WithdrawalAtomicTest` |
| `ERR_INVALID_AMOUNT` | amount is zero, negative or not a number (any `amount` field) | `DepositFundsTest`, `WithdrawalAtomicTest` |
| `ERR_ACCOUNT_INACTIVE` | account is frozen (status not ACTIVE) | `DepositFundsTest`, `WithdrawalAtomicTest` |
| `ERR_ACCOUNT_LOCKED` | sign-in while locked (HTTP 423) | `AuthenticationTest` |
| `ERR_INVALID_MFA` | wrong second-factor code, no session issued | `AuthenticationTest` |
| `ERR_BELOW_MIN_BALANCE` | savings debit would go below $100.00 (extra, more specific than the SRS) | `AccountRulesTest`, `WithdrawalAtomicTest` |

## 3. Gaps against the SRS (to decide as a team)

| # | SRS text | Current behavior | Suggested action |
|---|---|---|---|
| G1 | MFA mandatory | Fixed: no account service until MFA is set up; turning it off is removed. | Done |
| G2 | Code valid 30 seconds | Fixed: only the current 30 s step is accepted. | Done |
| G3 | UR-2: a customer can open both account types | One account per customer; the type is chosen at registration. | Allow several accounts per user (needs an account selector in the UI). |
| G4 | NFR 5.1: TLS 1.3 for all external communication | Fixed for production: `docker-compose.prod.yml` adds a Caddy proxy (TLS 1.3, Secure cookie). | Done |
| G5 | NFR 5.2: 95 % of queries under 200 ms; 99.9 % uptime | Not measured. Health check and Prometheus config exist. | Add a load test and a Prometheus alert. |
| G6 | SRS says "User ID" | The e-mail address is the user ID. | Document in the SRS glossary. |

## 4. Features that are not in the SRS

Password reset (forgot password), Face ID (WebAuthn), transfers between customers, payees, virtual cards, savings goals, admin dashboard, CSV statement, color palettes.
SRS 7.3 requires a GitHub issue labelled `change-request` for each of these before the SRS is updated.

## 5. Test naming

The RTM names the planned tests as JUnit classes (`AuthenticationTest.java`, …). The implementation is JavaScript, so the same classes exist as Node test files with the same names (`AuthenticationTest.test.js`, …) and run with Node's built-in test runner.
