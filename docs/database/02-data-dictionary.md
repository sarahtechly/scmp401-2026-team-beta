# Data Dictionary and 3NF Analysis

**SCMP 401 – Milestone 3 – Secure Web-Based Banking System** · Author: Hazhan (Database Lead)

This dictionary describes every column of the 5 tables in the **PostgreSQL production schema** ([`03-schema.sql`](03-schema.sql)). The SQLite prototype (`prototype/schema.sql`) has the same tables and column names; the only differences (money in `_cents`, interest in basis points, text dates) are listed at the end.

Column legend: **Null?** = may the column be empty (NULL)? · **Key / Index** = PK primary key, FK foreign key, UNIQUE index, index name.

---

## 1. `users` (schema `auth`)

One row per person who can sign in: customer, bank administrator or auditor.

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| user_id | UUID | NO | PK | `DEFAULT gen_random_uuid()` | Internal ID of the user |
| username | VARCHAR(50) | NO | UNIQUE index | | The "User ID" typed at login |
| full_name | VARCHAR(100) | NO | | | Name of the person |
| email | VARCHAR(254) | NO | UNIQUE index | | E-mail address; one account per address |
| phone | VARCHAR(20) | YES | | | Phone number (optional) |
| password_hash | VARCHAR(100) | NO | | BCrypt, cost 12 | BCrypt hash. The password itself is never stored |
| mfa_secret | VARCHAR(64) | NO | | | Base32 secret for the 6-digit TOTP code (should be encrypted by the application in production) |
| mfa_enrolled | BOOLEAN | NO | | `DEFAULT FALSE` | TRUE after the user confirmed a first code |
| role | VARCHAR(10) | NO | | `IN ('CUSTOMER','BANK_ADMIN','AUDITOR')`; default `'CUSTOMER'` | Decides what the user may do (RBAC) |
| status | VARCHAR(10) | NO | | `IN ('ACTIVE','LOCKED','DISABLED')`; default `'ACTIVE'` | LOCKED after 3 wrong passwords within 5 minutes |
| failed_login_count | INTEGER | NO | | `CHECK (failed_login_count >= 0)`; default 0 | Wrong passwords inside the current 5-minute window |
| first_failed_at | TIMESTAMPTZ | YES | | | Time of the first failure of the current window |
| locked_until | TIMESTAMPTZ | YES | | | Login blocked until this time (15 minutes after the lock) |
| created_at | TIMESTAMPTZ | NO | | `DEFAULT now()` | When the user registered |

## 2. `account_types` (schema `accounts`)

The parameters of each product. Only two rows: CURRENT and SAVINGS. An administrator can change them.

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| type_code | VARCHAR(10) | NO | PK | `IN ('CURRENT','SAVINGS')` | Code of the account type |
| display_name | VARCHAR(50) | NO | | | Name shown on screen, e.g. "Savings Account" |
| default_overdraft | DECIMAL(15,2) | NO | | `CHECK (default_overdraft BETWEEN 0 AND 500)` | Overdraft given to a new account of this type (500.00 Current, 0.00 Savings) |
| min_balance | DECIMAL(15,2) | NO | | `CHECK (min_balance >= 0)` | Minimum balance to keep (100.00 Savings, 0.00 Current) |
| annual_interest_rate | DECIMAL(5,4) | NO | | `CHECK (annual_interest_rate BETWEEN 0 AND 0.2000)` | Yearly interest as a fraction: `0.0250` = 2.5 %. Monthly interest is `I = B × (rate / 12)` |
| updated_at | TIMESTAMPTZ | YES | | | When an administrator last changed the row |
| updated_by | UUID | YES | FK → `auth.users(user_id)` | | The administrator who made the change |
| *(table check)* | | | | `CHECK (type_code = 'CURRENT' OR default_overdraft = 0)` | Only a Current Account may have an overdraft |

## 3. `accounts` (schema `accounts`)

One row per bank account. Each account belongs to one customer and has one type.

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| account_id | UUID | NO | PK | `DEFAULT gen_random_uuid()` | Internal ID |
| account_number | CHAR(10) | NO | UNIQUE index | `CHECK (account_number ~ '^[0-9]{10}$')` – 10 digits | Number shown to customers, used for external transfers |
| user_id | UUID | NO | FK → `auth.users(user_id)`; index `idx_accounts_user` | | The owner |
| type_code | VARCHAR(10) | NO | FK → `accounts.account_types(type_code)` | | CURRENT or SAVINGS |
| balance | DECIMAL(15,2) | NO | | `DEFAULT 0.00`; `CHECK (balance + overdraft_limit >= 0.00)` | Current balance. Opening balance is 0.00 |
| overdraft_limit | DECIMAL(15,2) | NO | | `CHECK (overdraft_limit BETWEEN 0 AND 500)`; `DEFAULT 0.00`; 0 for Savings | Overdraft agreed for **this** account |
| currency | CHAR(3) | NO | | `DEFAULT 'USD'` | Currency code |
| status | VARCHAR(10) | NO | | `IN ('ACTIVE','FROZEN','CLOSED')`; default `'ACTIVE'` | Frozen = no money moves |
| created_at | TIMESTAMPTZ | NO | | `DEFAULT now()` | When the account was opened |
| *(table check)* | | | | `CHECK (type_code = 'CURRENT' OR overdraft_limit = 0)` | Only a Current Account may have an overdraft |

## 4. `ledger_transactions` (schema `transactions`)

The money ledger: one row per deposit, withdrawal, transfer or interest posting. **Append-only**: a trigger blocks UPDATE, DELETE and TRUNCATE. This table is also the **associative entity** that resolves the many-to-many link between accounts.

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| tx_id | UUID | NO | PK | `DEFAULT gen_random_uuid()` | Transaction reference shown on the receipt |
| tx_type | VARCHAR(10) | NO | | `IN ('DEPOSIT','WITHDRAWAL','TRANSFER','INTEREST')` | Kind of transaction |
| status | VARCHAR(10) | NO | | `IN ('PENDING','COMPLETED','FAILED')` | Final result (rows are never updated, so they are written with their final status) |
| source_account_id | UUID | YES | FK → `accounts.accounts(account_id)`; index `idx_ledger_source (source_account_id, created_at)` | | Account the money leaves. NULL for DEPOSIT and INTEREST |
| target_account_id | UUID | YES | FK → `accounts.accounts(account_id)`; index `idx_ledger_target (target_account_id, created_at)` | | Account the money enters. NULL for WITHDRAWAL |
| amount | DECIMAL(15,2) | NO | | `CHECK (amount > 0)` | Amount moved (always positive) |
| source_balance_after | DECIMAL(15,2) | YES | | | Balance of the source account right after this transaction |
| target_balance_after | DECIMAL(15,2) | YES | | | Balance of the target account right after this transaction |
| description | VARCHAR(200) | YES | | | Note written by the customer |
| failure_code | VARCHAR(30) | YES | | `CHECK (status <> 'FAILED' OR failure_code IS NOT NULL)` | Error code when `status = 'FAILED'`, e.g. `ERR_INSUFFICIENT_FUNDS` |
| initiated_by | UUID | NO | FK → `auth.users(user_id)` | | The user who started it |
| created_at | TIMESTAMPTZ | NO | | `DEFAULT now()` | When it was recorded |
| *(table check)* | | | | `CHECK (source_account_id IS NULL OR target_account_id IS NULL OR source_account_id <> target_account_id)` | Source and target cannot be the same account |

## 5. `audit_logs` (schema `audit`)

Security audit trail. **Append-only** (trigger) and **hash-chained**: each row stores the hash of the row before it, so any change to history is detectable.

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| audit_id | BIGINT | NO | PK | `GENERATED ALWAYS AS IDENTITY` | Sequence number; defines the order of the chain |
| event_type | VARCHAR(50) | NO | | | e.g. `LOGIN_SUCCESS`, `TRANSFER`, `ACCOUNT_FROZEN` |
| outcome | VARCHAR(7) | NO | | `IN ('SUCCESS','FAILURE')` | Result of the event |
| user_id | UUID | YES | FK → `auth.users(user_id)` | | Who did it (NULL if unknown) |
| username_attempted | VARCHAR(50) | YES | | | User name typed at a failed login (the user may not exist) |
| account_id | UUID | YES | FK → `accounts.accounts(account_id)` | | Account concerned, if any |
| tx_id | UUID | YES | FK → `transactions.ledger_transactions(tx_id)`; index `idx_audit_tx` | | Transaction concerned, if any |
| ip_address | VARCHAR(45) | YES | | | Client IP (long enough for IPv6). Stored as text so the hashed text never changes |
| details | TEXT | YES | | | Extra data as JSON text (TEXT, not JSONB, so the hashed bytes never change) |
| prev_hash | CHAR(64) | NO | | | `entry_hash` of the previous row (64 zeros for the first row) |
| entry_hash | CHAR(64) | NO | UNIQUE index | | SHA-256 of this row's content together with `prev_hash` |
| created_at | TIMESTAMPTZ | NO | index `idx_audit_created` | `DEFAULT now()` | When the event happened |

---

## 6. Normalization (up to 3NF)

### First Normal Form (1NF)
Every column holds **one single value**: there are no lists, no repeating groups (for example, no `account1, account2, account3` columns in `users`; accounts are rows in their own table). Every table has a primary key, and each field is atomic. Details such as `details` (JSON text) are written once as a whole and are never searched piece by piece.

### Second Normal Form (2NF)
Every table has a **single-column primary key** (`user_id`, `type_code`, `account_id`, `tx_id`, `audit_id`). A partial dependency needs a *composite* key, so there can be none. Every non-key column depends on the **whole** key.

### Third Normal Form (3NF)
No non-key column depends on **another non-key column** (no transitive dependency). Each fact is stored in one place only.

**Example – interest rate and minimum balance.** The interest rate and the minimum balance depend on the account **type**, not on the individual account:

```
account_id → type_code → annual_interest_rate, min_balance, default_overdraft   (transitive dependency)
```

If these were columns of `accounts`, they would be copied into every account row. Changing the Savings rate would mean updating thousands of rows, and a missed row would give two different rates for the same product (an *update anomaly*). So we moved them to `account_types` (key `type_code`). `accounts` keeps only the foreign key `type_code`. The administrator changes one row and every Savings account follows.

**Why `overdraft_limit` stays in `accounts`.** `account_types.default_overdraft` is the **default** offered to a new account. `accounts.overdraft_limit` is the limit agreed for **that account**: an administrator can give one customer a different limit (0 to 500). It therefore depends on `account_id` (the key), not on `type_code`, so 3NF is kept.

**Other 3NF checks**

| Table | Functional dependency | 3NF? |
|---|---|---|
| `users` | `user_id → username, full_name, email, phone, password_hash, mfa_*, role, status, failed_login_count, first_failed_at, locked_until, created_at` | Yes. Every column describes the user itself. |
| `account_types` | `type_code → display_name, default_overdraft, min_balance, annual_interest_rate, updated_*` | Yes. |
| `accounts` | `account_id → account_number, user_id, type_code, balance, overdraft_limit, currency, status, created_at` | Yes. Type details are not repeated here. Owner details are not repeated either (only `user_id`). |
| `ledger_transactions` | `tx_id → tx_type, status, source_account_id, target_account_id, amount, *_balance_after, description, failure_code, initiated_by, created_at` | Yes. Account numbers and owner names are **not** copied in; they are reached through the foreign keys. |
| `audit_logs` | `audit_id → event_type, outcome, user_id, …, prev_hash, entry_hash, created_at` | Yes. |

**About `source_balance_after` / `target_balance_after`.** These look like duplicated data, but they are not. They record the balance **at that moment in history**, which cannot be recalculated later from the current balance in `accounts`. They are historical facts about the transaction, so storing them does not break 3NF.

### The $100 Savings minimum (important)

A Savings account **opens at 0.00**, but the bank rule says it must keep **100.00**. If the database CHECK said `balance >= 100` for Savings, it would reject the opening balance of 0.00. So the two rules are placed in two different layers:

| Rule | Where it is enforced | How |
|---|---|---|
| Never go **past the overdraft** (Current: −500.00, Savings: 0.00 overdraft) | **Database CHECK** (last line of defence) | `CHECK (balance + overdraft_limit >= 0.00)` |
| Savings must **keep at least 100.00** after a withdrawal or transfer | **Inside the transaction**, before the UPDATE | `floor = min_balance` for SAVINGS, `floor = -overdraft_limit` for CURRENT; the money moves only if `balance − amount ≥ floor`, otherwise `ERR_INSUFFICIENT_FUNDS` |

The CHECK is a safety net that the database applies to every single statement, whatever the application code does. The business rule with the $100 floor is checked **after the rows are locked** (see [`04-acid-transactions.md`](04-acid-transactions.md)), so the check and the update always see the same balance.

---

## 7. Prototype (SQLite) mapping

`prototype/schema.sql` uses the **same table and column names**, with these storage differences:

| Production column (PostgreSQL) | Prototype column (SQLite) |
|---|---|
| `accounts.balance` DECIMAL(15,2) | `accounts.balance_cents` INTEGER |
| `accounts.overdraft_limit` | `accounts.overdraft_limit_cents` |
| `account_types.default_overdraft`, `min_balance` | `default_overdraft_cents`, `min_balance_cents` |
| `account_types.annual_interest_rate` DECIMAL(5,4) (0.0250) | `annual_interest_bp` INTEGER (250 = 2.50 %) |
| `ledger_transactions.amount`, `source_balance_after`, `target_balance_after` | `amount_cents`, `source_balance_after_cents`, `target_balance_after_cents` |
| `UUID`, `TIMESTAMPTZ`, `BOOLEAN` | `TEXT` (UUID text, ISO-8601 UTC text), `INTEGER` 0/1 |
| `account_number` CHAR(10) with regex check | `TEXT` with `CHECK (length(account_number) = 10)` |
| `audit_id` BIGINT IDENTITY | `INTEGER PRIMARY KEY AUTOINCREMENT` |

Money in the prototype is stored as **whole cents** because SQLite has no exact decimal type, and floating-point numbers would give rounding errors (for example 0.1 + 0.2). The API still shows money as a string with 2 decimals, e.g. `"250.50"`.
