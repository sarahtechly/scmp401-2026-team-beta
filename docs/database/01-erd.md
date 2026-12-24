# Entity relationship diagrams (Crow's Foot)

## Conceptual

```mermaid
erDiagram
  USER ||--o{ ACCOUNT : owns
  ACCOUNT_TYPE ||--o{ ACCOUNT : classifies
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is source of"
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is target of"
  USER ||--o{ LEDGER_TRANSACTION : initiates
  USER |o--o{ AUDIT_LOG : "is subject of"
  LEDGER_TRANSACTION |o--o{ AUDIT_LOG : "is recorded in"
  ACCOUNT |o--o{ AUDIT_LOG : "is referred to in"
  USER |o--o{ ACCOUNT_TYPE : updates
```

Accounts are many-to-many with each other through transfers. `LEDGER_TRANSACTION` is the associative entity.

## Logical

```mermaid
erDiagram
  USER ||--o{ ACCOUNT : owns
  ACCOUNT_TYPE ||--o{ ACCOUNT : classifies
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is source of"
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is target of"
  USER ||--o{ LEDGER_TRANSACTION : initiates
  USER |o--o{ AUDIT_LOG : "is subject of"
  LEDGER_TRANSACTION |o--o{ AUDIT_LOG : "is recorded in"
  ACCOUNT |o--o{ AUDIT_LOG : "is referred to in"
  USER |o--o{ ACCOUNT_TYPE : updates
  USER {
    uuid user_id PK
    text username UK
    text full_name
    text email UK
    text phone
    text password_hash
    text mfa_secret
    boolean mfa_enrolled
    text role
    text status
    integer failed_login_count
    datetime first_failed_at
    datetime locked_until
    datetime created_at
  }
  ACCOUNT_TYPE {
    text type_code PK
    text display_name
    decimal default_overdraft
    decimal min_balance
    decimal annual_interest_rate
    datetime updated_at
    uuid updated_by FK
  }
  ACCOUNT {
    uuid account_id PK
    text account_number UK
    uuid user_id FK
    text type_code FK
    decimal balance
    decimal overdraft_limit
    text currency
    text status
    datetime created_at
  }
  LEDGER_TRANSACTION {
    uuid tx_id PK
    text tx_type
    text status
    uuid source_account_id FK
    uuid target_account_id FK
    decimal amount
    decimal source_balance_after
    decimal target_balance_after
    text description
    text failure_code
    uuid initiated_by FK
    datetime created_at
  }
  AUDIT_LOG {
    integer audit_id PK
    text event_type
    text outcome
    uuid user_id FK
    text username_attempted
    uuid account_id FK
    uuid tx_id FK
    text ip_address
    json details
    text prev_hash
    text entry_hash UK
    datetime created_at
  }
```

## Physical (PostgreSQL)

```mermaid
erDiagram
  USER ||--o{ ACCOUNT : owns
  ACCOUNT_TYPE ||--o{ ACCOUNT : classifies
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is source of"
  ACCOUNT |o--o{ LEDGER_TRANSACTION : "is target of"
  USER ||--o{ LEDGER_TRANSACTION : initiates
  USER |o--o{ AUDIT_LOG : "is subject of"
  LEDGER_TRANSACTION |o--o{ AUDIT_LOG : "is recorded in"
  ACCOUNT |o--o{ AUDIT_LOG : "is referred to in"
  USER |o--o{ ACCOUNT_TYPE : updates
  USER {
    uuid user_id PK
    varchar(50) username UK
    varchar(100) full_name
    varchar(254) email UK
    varchar(20) phone
    varchar(60) password_hash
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
    decimal(5_2) annual_interest_rate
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
    varchar(40) failure_code
    uuid initiated_by FK
    timestamptz created_at
  }
  AUDIT_LOG {
    bigint audit_id PK
    varchar(40) event_type
    varchar(10) outcome
    uuid user_id FK
    varchar(50) username_attempted
    uuid account_id FK
    uuid tx_id FK
    inet ip_address
    jsonb details
    char(64) prev_hash
    char(64) entry_hash UK
    timestamptz created_at
  }
```

Note: Mermaid does not allow a comma in a type, so `decimal(15_2)` means `DECIMAL(15,2)`.
