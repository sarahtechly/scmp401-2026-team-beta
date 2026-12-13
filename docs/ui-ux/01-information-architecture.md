# 1. Information Architecture (IA) Map

**Project:** Secure Web-Based Banking System, Team Beta
**Milestone:** 3 (Sprint 3)
**Owner:** Product Owner, with the UI/UX Lead
**Source file:** [`01-ia-map.drawio`](01-ia-map.drawio) (open it in draw.io / app.diagrams.net)

The IA map shows every screen of the system and how users move between them. Screens are grouped by **authentication state** (signed out or signed in) and by **role** (Customer, Bank Administrator, Auditor).

![Information architecture map](01-ia-map.png)

## 1.1 Screen inventory

| Area | Screen | Purpose | Source (SRS / Milestone 3 brief) |
|---|---|---|---|
| Signed out | Sign in | User ID + password (step 1 of 2) | UR-1, SR-1.1, SR-1.2 |
| Signed out | MFA code | 6-digit TOTP code (step 2 of 2) | UR-1, SR-1.3 |
| Signed out | Register | Create a login (name, user ID, email, phone, password) | M3 brief – journey 1 |
| Signed out | MFA setup | Add the setup key to an authenticator app and confirm the first code | M3 brief – journey 1, SR-1.3 |
| Customer | Dashboard (home) | Current and Savings account cards with live balances, recent activity | UR-3, SR-3.3, M3 journey 2 |
| Customer | Transfer money | Move money to one of my accounts or to another customer of this bank | SR-2.1, SR-2.3, M3 journey 3 |
| Customer | Deposit / Withdraw | Add or take money from one account | UR-4, UR-5, SR-3.1, SR-3.2 |
| Customer | Transaction history | List of my transactions, filtered by account, type and status | SR-3.4, M3 prototype audit view |
| Customer | Open an account | Open a Current or Savings account (opening balance $0.00) | UR-2, SR-2.4 |
| Customer (modal) | Overdraft warning | Shown before a transfer takes a Current Account below $0.00 | SR-2.1, M3 journey 3 |
| Customer (modal) | Insufficient funds | Shown when the amount is more than the available money (`ERR_INSUFFICIENT_FUNDS`) | SR-2.1, SR-2.3, M3 journey 3 |
| Customer | Transfer receipt | Transaction ID, amount, accounts, balance after | SR-3.4, M3 journey 3 |
| Bank Administrator | Customers & accounts (home) | Search customers, see their accounts and status | M3 journey 4, RBAC (doc 06) |
| Bank Administrator (modal) | Freeze / Unfreeze | Confirm with a written reason; a frozen account cannot move money | M3 journey 4, RBAC (doc 06) |
| Bank Administrator (modal) | Unlock login | Unlock a customer locked after 3 failed logins | SR-1.2, M3 journey 4 |
| Bank Administrator | System parameters | Overdraft limit (max $500), Savings minimum balance, interest rate | SR-2.1, SR-2.2, SR-2.3, M3 journey 4 |
| Auditor | Audit log (home) | Filter by date range, transaction ID, event type and outcome | SR-3.4, M3 journey 4 |
| Auditor | Verify integrity | Checks that no audit entry was changed (hash chain) | SR-3.4 |

## 1.2 Navigation rules

| Rule | Why |
|---|---|
| Signed-out users can only reach Sign in, MFA code, Register and MFA setup. | Nothing private is reachable without a session. |
| A session starts only after the password **and** the MFA code are correct. | Two-factor authentication (UR-1, SR-1.3). |
| After sign-in, each role goes to its own home screen: Customer → Dashboard, Bank Administrator → Customers & accounts, Auditor → Audit log. | Users only see the screens their role allows (RBAC, deny by default – doc 06). |
| **Register** always creates a **Customer**. Bank Administrator and Auditor logins are created by the bank, not through Register. | Nobody can give themselves a staff role. |
| Every signed-in screen has the same top bar: menu, user name, session timer and Sign out. | Consistent navigation; the user always knows how long the session lasts. |
| The session ends after 30 minutes, then the user returns to Sign in. | Session security (SR-1.4). |
| Risky or destructive actions (using the overdraft, freezing an account, unlocking a login) always open a confirmation modal. | Prevents user errors during critical actions. |
| The Bank Administrator has no link to the audit log, and the Auditor has no buttons that change data. | Separation of duties: an admin cannot hide their own actions. |
