# Entity-Relationship Diagram (Crow's Foot)

**SCMP 401 – Milestone 3 – Secure Web-Based Banking System** · Author: Hazhan (Database Lead)

The database has **5 entities**. This page shows them at three levels of detail, as the brief asks. GitHub draws the Mermaid diagrams below in **Crow's Foot** notation.

| Entity | PostgreSQL table (production) | SQLite table (prototype) |
|---|---|---|
| USER | `auth.users` | `users` |
| ACCOUNT_TYPE | `accounts.account_types` | `account_types` |
| ACCOUNT | `accounts.accounts` | `accounts` |
| LEDGER_TRANSACTION | `transactions.ledger_transactions` | `ledger_transactions` |
| AUDIT_LOG | `audit.audit_logs` | `audit_logs` |

**How to read Crow's Foot symbols**

| Symbol | Meaning |
|---|---|
| `\|\|` | exactly one |
| `\|o` | zero or one |
| `o{` | zero or many (the "crow's foot") |
| `\|{` | one or many |

---

## 1. Conceptual model

Only **entities and relationships**. No columns.

```mermaid
erDiagram
  USER ||--o{ ACCOUNT : owns
  ACCOUNT_TYPE ||--o{ ACCOUNT : classifies
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is source of"
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is target of"
  USER ||--o{ LEDGER_TRANSACTION : initiates
  USER |o--o{ AUDIT_LOG : "is subject of"
  LEDGER_TRANSACTION |o--o{ AUDIT_LOG : "is recorded in"
  USER |o--o{ ACCOUNT_TYPE : "last updated"
```

### Relationships and cardinality

| Relationship | Cardinality | Foreign key | Explanation |
|---|---|---|---|
| USER owns ACCOUNT | 1 : N | `accounts.user_id` | A customer can have many accounts; every account has exactly one owner. |
| ACCOUNT_TYPE classifies ACCOUNT | 1 : N | `accounts.type_code` | Many accounts share one type (CURRENT or SAVINGS). |
| ACCOUNT is source of LEDGER_TRANSACTION | 1 : N | `ledger_transactions.source_account_id` | One account can be the source of many transactions. It is optional (NULL) for a DEPOSIT or INTEREST. |
| ACCOUNT is target of LEDGER_TRANSACTION | 1 : N | `ledger_transactions.target_account_id` | One account can be the target of many transactions. It is optional (NULL) for a WITHDRAWAL. |
| **ACCOUNT ↔ ACCOUNT** (through transfers) | **M : N** | resolved by `ledger_transactions` | An account sends money to many accounts and receives from many. A many-to-many link cannot be stored directly, so the **associative entity** `ledger_transactions` holds one row per transfer with both account ids. |
| USER initiates LEDGER_TRANSACTION | 1 : N | `ledger_transactions.initiated_by` | Every transaction is started by exactly one user. |
| USER is subject of AUDIT_LOG | 1 : N | `audit_logs.user_id` | A user has many audit entries. It is optional because a failed login with an unknown user name has no user. |
| LEDGER_TRANSACTION is recorded in AUDIT_LOG | 1 : N | `audit_logs.tx_id` | A transaction can have several audit entries. It is optional because a login event has no transaction. |
| USER last updated ACCOUNT_TYPE | 1 : N | `account_types.updated_by` | Records which administrator last changed the type parameters. |

> The audit log also has an optional link to `accounts` (`audit_logs.account_id`). It is drawn in the logical and physical models.

---

## 2. Logical model

Adds the **attributes**, with **PK** (primary key), **FK** (foreign key) and **UK** (unique key). The types are **generic domain types**, not SQL types:
`id` = unique identifier, `text`, `number` (whole number), `money`, `flag` (yes/no), `datetime`.
(Mermaid needs a type word for each attribute, so we use these neutral words.)

```mermaid
erDiagram
  USER ||--o{ ACCOUNT : owns
  ACCOUNT_TYPE ||--o{ ACCOUNT : classifies
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is source of"
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is target of"
  USER ||--o{ LEDGER_TRANSACTION : initiates
  USER |o--o{ AUDIT_LOG : "is subject of"
  ACCOUNT |o--o{ AUDIT_LOG : "is concerned by"
  LEDGER_TRANSACTION |o--o{ AUDIT_LOG : "is recorded in"
  USER |o--o{ ACCOUNT_TYPE : "last updated"

  USER {
    id user_id PK
    text username UK
    text full_name
    text email UK
    text phone
    text password_hash
    text mfa_secret
    flag mfa_enrolled
    text role
    text status
    number failed_login_count
    datetime first_failed_at
    datetime locked_until
    datetime created_at
  }
  ACCOUNT_TYPE {
    text type_code PK
    text display_name
    money default_overdraft
    money min_balance
    number annual_interest_rate
    datetime updated_at
    id updated_by FK
  }
  ACCOUNT {
    id account_id PK
    text account_number UK
    id user_id FK
    text type_code FK
    money balance
    money overdraft_limit
    text currency
    text status
    datetime created_at
  }
  LEDGER_TRANSACTION {
    id tx_id PK
    text tx_type
    text status
    id source_account_id FK
    id target_account_id FK
    money amount
    money source_balance_after
    money target_balance_after
    text description
    text failure_code
    id initiated_by FK
    datetime created_at
  }
  AUDIT_LOG {
    number audit_id PK
    text event_type
    text outcome
    id user_id FK
    text username_attempted
    id account_id FK
    id tx_id FK
    text ip_address
    text details
    text prev_hash
    text entry_hash UK
    datetime created_at
  }
```

---

## 3. Physical model (PostgreSQL)

The same model with the **PostgreSQL types** used in [`03-schema.sql`](03-schema.sql).

> **Note on `decimal(15_2)`:** Mermaid does not allow a comma inside a type, so `decimal(15_2)` means **`DECIMAL(15,2)`** (15 digits in total, 2 after the decimal point). In the same way `decimal(5_4)` means `DECIMAL(5,4)`.

```mermaid
erDiagram
  USER ||--o{ ACCOUNT : owns
  ACCOUNT_TYPE ||--o{ ACCOUNT : classifies
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is source of"
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is target of"
  USER ||--o{ LEDGER_TRANSACTION : initiates
  USER |o--o{ AUDIT_LOG : "is subject of"
  ACCOUNT |o--o{ AUDIT_LOG : "is concerned by"
  LEDGER_TRANSACTION |o--o{ AUDIT_LOG : "is recorded in"
  USER |o--o{ ACCOUNT_TYPE : "last updated"

  USER {
    uuid user_id PK
    varchar(50) username UK
    varchar(100) full_name
    varchar(254) email UK
    varchar(20) phone
    varchar(100) password_hash
    varchar(64) mfa_secret
    boolean mfa_enrolled
    varchar(10) role
    varchar(10) status
    integer failed_login_count
    timestamptz first_failed_at
    timestamptz locked_until
    timestamptz created_at
  }
  ACCOUNT_TYPE {
    varchar(10) type_code PK
    varchar(50) display_name
    decimal(15_2) default_overdraft
    decimal(15_2) min_balance
    decimal(5_4) annual_interest_rate
    timestamptz updated_at
    uuid updated_by FK
  }
  ACCOUNT {
    uuid account_id PK
    char(10) account_number UK
    uuid user_id FK
    varchar(10) type_code FK
    decimal(15_2) balance
    decimal(15_2) overdraft_limit
    char(3) currency
    varchar(10) status
    timestamptz created_at
  }
  LEDGER_TRANSACTION {
    uuid tx_id PK
    varchar(10) tx_type
    varchar(10) status
    uuid source_account_id FK
    uuid target_account_id FK
    decimal(15_2) amount
    decimal(15_2) source_balance_after
    decimal(15_2) target_balance_after
    varchar(200) description
    varchar(30) failure_code
    uuid initiated_by FK
    timestamptz created_at
  }
  AUDIT_LOG {
    bigint audit_id PK
    varchar(50) event_type
    varchar(7) outcome
    uuid user_id FK
    varchar(50) username_attempted
    uuid account_id FK
    uuid tx_id FK
    varchar(45) ip_address
    text details
    char(64) prev_hash
    char(64) entry_hash UK
    timestamptz created_at
  }
```

### Differences in the SQLite prototype (`prototype/schema.sql`)

The prototype has the **same tables, columns and relationships**. Only the storage types differ, because SQLite has no exact decimal type:

| Production (PostgreSQL) | Prototype (SQLite) |
|---|---|
| `DECIMAL(15,2)` money (`balance`, `amount`, …) | `INTEGER` **whole cents**, column names end in `_cents` (`balance_cents`, `amount_cents`, …) |
| `annual_interest_rate DECIMAL(5,4)` (0.0250) | `annual_interest_bp INTEGER` (basis points, `250` = 2.50 %) |
| `UUID`, `TIMESTAMPTZ`, `BOOLEAN` | `TEXT` (UUID text, ISO-8601 UTC text) and `INTEGER 0/1` |
| 4 schemas (`auth`, `accounts`, `transactions`, `audit`) | one flat database file `prototype/bank.db` |

> **Diagram file:** an optional draw.io version, `01-erd-physical.png`, can be exported from the physical model above.
