# Data dictionary

## users

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| user_id | UUID | NO | PK |  | Internal ID |
| username | VARCHAR(50) | NO | UNIQUE |  | Sign-in name |
| full_name | VARCHAR(100) | NO |  |  | Person's name |
| email | VARCHAR(254) | NO | UNIQUE |  | Email address |
| phone | VARCHAR(20) | YES |  |  | Phone number |
| password_hash | VARCHAR(60) | NO |  | BCrypt, cost 12 | Hashed password |
| mfa_secret | VARCHAR(64) | NO |  | Base32 | TOTP secret |
| mfa_enrolled | BOOLEAN | NO |  |  | MFA set up |
| role | VARCHAR(10) | NO |  | CUSTOMER, BANK_ADMIN, AUDITOR | Access role |
| status | VARCHAR(10) | NO |  | ACTIVE, LOCKED, DISABLED | Login state |
| failed_login_count | INTEGER | NO |  | >= 0 | Wrong password count |
| first_failed_at | TIMESTAMPTZ | YES |  |  | Start of 5-minute window |
| locked_until | TIMESTAMPTZ | YES |  |  | End of lockout |
| created_at | TIMESTAMPTZ | NO |  | default now() | Registration time |

## account_types

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| type_code | VARCHAR(10) | NO | PK | CURRENT, SAVINGS | Account type |
| display_name | VARCHAR(50) | NO |  |  | Name on screen |
| default_overdraft | DECIMAL(15,2) | NO |  | 0 to 500; 0 for Savings | Overdraft for new accounts |
| min_balance | DECIMAL(15,2) | NO |  | >= 0 | Required minimum |
| annual_interest_rate | DECIMAL(5,2) | NO |  | 0 to 20 (%) | Yearly interest |
| updated_at | TIMESTAMPTZ | YES |  |  | Last change |
| updated_by | UUID | YES | FK users |  | Admin who changed it |

## accounts

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| account_id | UUID | NO | PK |  | Internal ID |
| account_number | CHAR(10) | NO | UNIQUE index | 10 digits | Shown to customers |
| user_id | UUID | NO | FK users, index |  | Owner |
| type_code | VARCHAR(10) | NO | FK account_types |  | Account type |
| balance | DECIMAL(15,2) | NO |  | balance + overdraft_limit >= 0 | Current balance |
| overdraft_limit | DECIMAL(15,2) | NO |  | 0 to 500; 0 for Savings | Agreed overdraft |
| currency | CHAR(3) | NO |  | default USD | Currency |
| status | VARCHAR(10) | NO |  | ACTIVE, FROZEN, CLOSED | Frozen = no money moves |
| created_at | TIMESTAMPTZ | NO |  | default now() | Opening time |

## ledger_transactions

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| tx_id | UUID | NO | PK |  | Transaction ID |
| tx_type | VARCHAR(10) | NO |  | DEPOSIT, WITHDRAWAL, TRANSFER, INTEREST | Kind |
| status | VARCHAR(10) | NO |  | PENDING, COMPLETED, FAILED | Result |
| source_account_id | UUID | YES | FK accounts, index | differs from target | Money from |
| target_account_id | UUID | YES | FK accounts, index | differs from source | Money to |
| amount | DECIMAL(15,2) | NO |  | > 0 | Amount |
| source_balance_after | DECIMAL(15,2) | YES |  |  | Source balance afterwards |
| target_balance_after | DECIMAL(15,2) | YES |  |  | Target balance afterwards |
| description | VARCHAR(200) | YES |  |  | Note |
| failure_code | VARCHAR(40) | YES |  | required if FAILED | Error code |
| initiated_by | UUID | NO | FK users |  | Who started it |
| created_at | TIMESTAMPTZ | NO | index with account | default now() | Time |

## audit_logs

| Field | SQL type | Null? | Key / Index | Constraint | Description |
|---|---|---|---|---|---|
| audit_id | BIGINT | NO | PK | identity | Entry number |
| event_type | VARCHAR(40) | NO |  |  | What happened |
| outcome | VARCHAR(10) | NO |  | SUCCESS, FAILURE | Result |
| user_id | UUID | YES | FK users |  | Who |
| username_attempted | VARCHAR(50) | YES |  |  | Name typed at sign-in |
| account_id | UUID | YES | FK accounts |  | Account involved |
| tx_id | UUID | YES | FK ledger, index |  | Transaction involved |
| ip_address | INET | YES |  |  | Client address |
| details | JSONB | YES |  |  | Extra data |
| prev_hash | CHAR(64) | NO |  |  | Previous entry's hash |
| entry_hash | CHAR(64) | NO | UNIQUE |  | This entry's hash |
| created_at | TIMESTAMPTZ | NO | index | default now() | Time |

## Normalisation (3NF)
- **1NF:** every column holds one value; there are no repeating groups.
- **2NF:** every table has a single-column primary key, so there are no partial dependencies.
- **3NF:** no non-key column depends on another non-key column. Interest rate and minimum balance depend on the account **type**, so they live in `account_types`. Copying them into every account would cause update anomalies.
- **overdraft_limit** is in `accounts` because it is agreed for that account, so it depends on `account_id`.

**Savings minimum:** a Savings account opens at $0.00 but transfers must leave $100.00. The database CHECK only stops going past the overdraft; the $100 rule is checked inside the transaction.
