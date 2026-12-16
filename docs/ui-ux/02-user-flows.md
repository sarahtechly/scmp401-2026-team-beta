# 2. User Interaction Flows

**Project:** Secure Web-Based Banking System, Team Beta
**Milestone:** 3 (Sprint 3)
**Owner:** Product Owner, with the UI/UX Lead
**Source file:** [`02-user-flows.drawio`](02-user-flows.drawio) (one page per flow; open it in draw.io / app.diagrams.net)

These diagrams show, step by step, how a user moves through the 4 core journeys of the system: every screen, every decision, every API call and every error state.

**How to read the diagrams**

| Shape | Meaning |
|---|---|
| Dark blue pill | Start or end of the journey |
| White box (blue border) | A screen the user sees |
| Light blue box (blue border) | Home screen of a role |
| Purple box | API call or server-side step |
| Yellow diamond | Decision (Yes / No) |
| Orange dashed box | Modal (pop-up) |
| Red box | Error state (banner or modal with an error code) |
| Green box | Success |

---

## 2.1 Flow 1 – User Registration & MFA Enrolment

![User flow 1 – registration and MFA enrolment](02-flow-1-registration-mfa.png)

| Step | What happens | Error state |
|---|---|---|
| 1 | The new customer fills in name, user ID, email, phone and password. | |
| 2 | The browser checks the password rules (10+ characters, a letter and a number, both entries match) before sending anything. | A checklist shows which rule fails. |
| 3 | `POST /api/v1/auth/register` – the server checks that the user ID and email are new. | `ERR_DUPLICATE` (409) |
| 4 | The server stores only a **BCrypt hash (cost 12)** of the password (SR-1.1) and creates a TOTP secret. | |
| 5 | The customer adds the setup key to an authenticator app and enters the first 6-digit code. | `ERR_INVALID_MFA` (401) |
| 6 | `POST /api/v1/auth/mfa/verify` – a **JWT session token (30 minutes)** is issued and the dashboard opens. A new customer has no accounts yet, so the dashboard shows **Open an account** (opening balance $0.00, SR-2.4). | |

## 2.2 Flow 2 – Secure Login, Dashboard & Balance Inquiry

![User flow 2 – login, dashboard and balance inquiry](02-flow-2-dashboard.png)

| Step | What happens | Error state |
|---|---|---|
| 1 | The customer signs in with user ID and password (`POST /api/v1/auth/login`). | |
| 2 | A locked account cannot sign in (SR-1.2). The customer can try again after 15 minutes, or after the Bank Administrator unlocks it. | `ERR_ACCOUNT_LOCKED` (403) |
| 3 | A wrong password is counted: 3 wrong in 5 minutes locks the account for 15 minutes. | `ERR_INVALID_CREDENTIALS` (401) |
| 4 | Step 2: the 6-digit MFA code (SR-1.3). | `ERR_INVALID_MFA` (401) |
| 5 | The JWT is sent as `Authorization: Bearer <token>` on every request (SR-1.4). | |
| 6 | `GET /api/v1/accounts/me` – the dashboard renders **two separate cards**: Current (balance, $500.00 overdraft limit, available to spend, overdraft in use) and Savings (balance, $100.00 minimum, available to move, 2.5% interest). | |
| 7 | `GET /api/v1/transactions/history` – the recent activity feed. | |
| 8 | Balances refresh after every transaction (live updates). The dashboard stays open until the customer signs out or the 30-minute session ends. | |

## 2.3 Flow 3 – Fund Transfer & Overdraft Exception Handler

![User flow 3 – fund transfer and overdraft handling](02-flow-3-transfer-overdraft.png)

| Step | What happens | Error state |
|---|---|---|
| 1 | The customer chooses the **From** account, the **To** account (internal: one of their own accounts; external: another customer of this bank by 10-digit account number), the amount and a reference. The **To** list never offers the **From** account. | `ERR_SAME_ACCOUNT` (400) if the server receives one |
| 2 | The browser checks the amount format. | `ERR_INVALID_AMOUNT` (400) |
| 3 | The browser checks the available money: Current = balance + $500.00 overdraft (SR-2.1), Savings = balance − $100.00 minimum (SR-2.3). | Error modal `ERR_INSUFFICIENT_FUNDS` |
| 4 | If a Current Account would go below $0.00, the **overdraft warning modal** shows the balance after and the overdraft used; otherwise a normal confirmation modal is shown. | |
| 5 | `POST /api/v1/transfers` – the server starts a transaction, **locks both account rows** (`SELECT … FOR UPDATE`), and checks the floor and account status again. | `ERR_INSUFFICIENT_FUNDS` / `ERR_ACCOUNT_INACTIVE` (409), `ERR_NOT_FOUND` (404, wrong account number) – ROLLBACK, nothing changes |
| 6 | Debit, credit, ledger record and audit entry are written together, then **COMMIT**. | |
| 7 | The **receipt** shows the transaction ID, date, amount, accounts and balance after; the dashboard shows the new balances. | |

*Worked example (SRS 4.2):* Current balance $200.00, transfer $600.00 → balance −$400.00, allowed with the overdraft warning. Transfer $750.00 → −$550.00, rejected with `ERR_INSUFFICIENT_FUNDS`.

## 2.4 Flow 4 – Administrative Audit & Account Management

![User flow 4 – administration and audit](02-flow-4-admin-audit.png)

**Bank Administrator**

| Step | What happens | Error state |
|---|---|---|
| 1 | Signs in with password + MFA code; the JWT carries the role `BANK_ADMIN`. | Same as Flow 2 |
| 2 | Searches customers on the Customers & accounts screen. | |
| 3a | **Freeze / Unfreeze:** a confirmation modal asks for a reason; the account becomes `FROZEN` and no money can move in or out. | Later transfers get `ERR_ACCOUNT_INACTIVE` (409) |
| 3b | **Unlock login:** unlocks a customer locked after 3 failed logins. | |
| 3c | **System parameters:** changes the overdraft limit (max $500.00), the Savings minimum balance or the interest rate. | `ERR_VALIDATION` (400) if outside the limits |
| 4 | Every admin action is written to the audit log (who, what, when, reason). | |

**Auditor**

| Step | What happens | Error state |
|---|---|---|
| 1 | Signs in with password + MFA code; the JWT carries the role `AUDITOR`. | |
| 2 | Filters the audit log by **date/time range**, **transaction ID**, event type and outcome (`GET /api/v1/audit/logs`). | |
| 3 | Clicks **Verify integrity** – the server re-computes the hash chain to prove no entry was changed. | Shows the first broken entry if tampered |

**Separation of duties:** the Bank Administrator cannot open the audit log (`ERR_FORBIDDEN`, 403) and cannot move money; the Auditor can only read.
