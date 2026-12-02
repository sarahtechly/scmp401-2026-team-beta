# 3. Component & Interface Breakdown

![Component diagram](03-component-diagram.png)

## Architecture overview

The banking system uses a modular monolith: Authentication, Accounts, Transactions and Audit run within one application. Each module has an API layer, an application layer, a domain layer and a data access layer. Modules communicate through public interfaces rather than accessing another module's internal implementation or tables.

## Modules and interfaces

| Module | Public interface | Function | Purpose |
|---|---|---|---|
| Authentication | `AuthService` | `login` | Authenticate a user and initiate the login process. |
| Authentication | `AuthService` | `verifyMfa` | Verify the second authentication factor. |
| Authentication | `AuthService` | `logout` | End the active session. |
| Authentication | `AuthService` | `validateSession` | Check whether a session is valid. |
| Accounts | `AccountService` | `createAccount` | Validate required fields and type, then create a unique, ACTIVE account with a USD 0.00 opening balance (SR-2.4). |
| Accounts | `AccountService` | `getAccount` | Retrieve account information. |
| Accounts | `AccountService` | `getAccountRules` | Return the account type and relevant balance limits. |
| Accounts | `AccountService` | `applyMonthlyInterest` | Calculate savings interest once per month, rounded to the nearest cent, and request posting through `TransactionService.creditInterest` (SR-2.2). |
| Transactions | `TransactionService` | `deposit` | Process a deposit. |
| Transactions | `TransactionService` | `withdraw` | Process a withdrawal after checking account rules. |
| Transactions | `TransactionService` | `getBalance` | Retrieve the current balance. |
| Transactions | `TransactionService` | `creditInterest` | Credit calculated savings interest to the balance and record it in the ledger once per month. |
| Audit | `AuditService` | `record` | Record a supplied audit event. |

## Internal layers

- **API layer:** Receives requests or calls to the module.
- **Application layer:** Coordinates the use case and calls other public interfaces when needed.
- **Domain layer:** Contains the module's business rules.
- **Data access layer:** Reads and writes the module's own SQL schema.

## Dependencies between modules

| Calling module | Called interface | Data / purpose |
|---|---|---|
| Transactions | `AccountService` | Account type and limits for transaction validation. |
| Transactions | `AuditService.record` | Deposit and withdrawal events. |
| Authentication | `AuditService.record` | Login, failed-login and lockout events. |
| Accounts | `AuditService.record` | Account creation events. |
| Accounts | `AuthService.validateSession` | Check the user's session. |
| Transactions | `AuthService.validateSession` | Check the user's session. |
| Accounts | `TransactionService.creditInterest` | Interest credit: account, calculated amount and applicable month. |

## Account business rules

The Accounts domain provides the rules in SR-2.1 to SR-2.4; Transactions applies the relevant withdrawal limit when processing a request.

| Rule | Current Account | Savings Account |
|---|---|---|
| Lowest permitted balance after withdrawal | USD -500.00 | USD 100.00 |
| Withdrawal permitted if | `Balance - A >= -500` | `Balance - A >= 100` |
| Interest | None | `I = B * (0.025 / 12)` |
| Interest posting | Not applicable | Last calendar day of each month, once per month |

`A` is the withdrawal amount. `B` is the minimum daily balance in the month. Interest is rounded to the nearest cent, credited and recorded in the ledger. New accounts start with a balance of USD 0.00 as specified in SR-2.4; the savings minimum applies to withdrawal validation.

## Data flow example: a withdrawal

1. The client requests a withdrawal of USD 600 from a Current Account with a balance of USD 200 through `TransactionService.withdraw`.
2. Transactions calls `AuthService.validateSession` to validate the session and stops if it is invalid.
3. Transactions calls `AccountService.getAccountRules` to retrieve the account type and its USD -500 overdraft floor.
4. Transactions obtains the current balance through its own data access layer and checks `200 - 600 = -400`, which is greater than or equal to -500. The withdrawal is permitted.
5. Transactions writes the withdrawal and resulting balance through its data access layer and calls `AuditService.record` to record the event. The successful withdrawal and associated writes are coordinated within one database transaction.
6. On success, the system returns confirmation and the new balance of USD -400. If the amount were USD 750 instead, the resulting balance would be USD -550 and the withdrawal would be rejected with `ERR_INSUFFICIENT_FUNDS`.

## Rules

- Modules only call each other's public interfaces.
- Each module only reads and writes its own database schema: `auth`, `accounts`, `transactions` or `audit`.
- The four schemas belong to one SQL database. A shared transaction boundary can coordinate the writes through the respective module interfaces without allowing cross-schema table access.
- Accounts calculates the monthly savings interest and calls `TransactionService.creditInterest`, which updates the balance and records the credit in the Transactions ledger without cross-schema access.
