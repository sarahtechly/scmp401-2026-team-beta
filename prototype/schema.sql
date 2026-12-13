PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
  user_id             TEXT PRIMARY KEY,                       -- UUID
  username            TEXT NOT NULL UNIQUE,
  full_name           TEXT NOT NULL,
  email               TEXT NOT NULL UNIQUE,
  phone               TEXT,
  password_hash       TEXT NOT NULL,                          -- BCrypt, cost 12
  mfa_secret          TEXT NOT NULL,                          -- Base32 TOTP secret
  mfa_enrolled        INTEGER NOT NULL DEFAULT 0 CHECK (mfa_enrolled IN (0, 1)),
  role                TEXT NOT NULL DEFAULT 'CUSTOMER' CHECK (role IN ('CUSTOMER', 'BANK_ADMIN', 'AUDITOR')),
  status              TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'LOCKED', 'DISABLED')),
  failed_login_count  INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
  first_failed_at     TEXT,
  locked_until        TEXT,
  created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS account_types (
  type_code               TEXT PRIMARY KEY CHECK (type_code IN ('CURRENT', 'SAVINGS')),
  display_name            TEXT NOT NULL,
  default_overdraft_cents INTEGER NOT NULL CHECK (default_overdraft_cents BETWEEN 0 AND 50000),
  min_balance_cents       INTEGER NOT NULL CHECK (min_balance_cents >= 0),
  annual_interest_bp      INTEGER NOT NULL CHECK (annual_interest_bp BETWEEN 0 AND 2000),  -- 250 = 2.50 %
  updated_at              TEXT,
  updated_by              TEXT REFERENCES users (user_id),
  CHECK (type_code = 'CURRENT' OR default_overdraft_cents = 0)
);

CREATE TABLE IF NOT EXISTS accounts (
  account_id            TEXT PRIMARY KEY,                     -- UUID
  account_number        TEXT NOT NULL UNIQUE CHECK (length(account_number) = 10),
  user_id               TEXT NOT NULL REFERENCES users (user_id),
  type_code             TEXT NOT NULL REFERENCES account_types (type_code),
  balance_cents         INTEGER NOT NULL DEFAULT 0,
  overdraft_limit_cents INTEGER NOT NULL DEFAULT 0 CHECK (overdraft_limit_cents BETWEEN 0 AND 50000),
  currency              TEXT NOT NULL DEFAULT 'USD',
  status                TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE', 'FROZEN', 'CLOSED')),
  created_at            TEXT NOT NULL,
  CHECK (balance_cents + overdraft_limit_cents >= 0),          -- never past the overdraft
  CHECK (type_code = 'CURRENT' OR overdraft_limit_cents = 0)    -- only Current has an overdraft
);
CREATE INDEX IF NOT EXISTS idx_accounts_user ON accounts (user_id);

CREATE TABLE IF NOT EXISTS ledger_transactions (
  tx_id                      TEXT PRIMARY KEY,                -- UUID
  tx_type                    TEXT NOT NULL CHECK (tx_type IN ('DEPOSIT', 'WITHDRAWAL', 'TRANSFER', 'INTEREST')),
  status                     TEXT NOT NULL CHECK (status IN ('PENDING', 'COMPLETED', 'FAILED')),
  source_account_id          TEXT REFERENCES accounts (account_id),   -- NULL for DEPOSIT / INTEREST
  target_account_id          TEXT REFERENCES accounts (account_id),   -- NULL for WITHDRAWAL
  amount_cents               INTEGER NOT NULL CHECK (amount_cents > 0),
  source_balance_after_cents INTEGER,
  target_balance_after_cents INTEGER,
  description                TEXT,
  failure_code               TEXT,                                    -- e.g. ERR_INSUFFICIENT_FUNDS when FAILED
  initiated_by               TEXT NOT NULL REFERENCES users (user_id),
  created_at                 TEXT NOT NULL,
  CHECK (source_account_id IS NULL OR target_account_id IS NULL OR source_account_id <> target_account_id),
  CHECK (status <> 'FAILED' OR failure_code IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS idx_ledger_source  ON ledger_transactions (source_account_id, created_at);
CREATE INDEX IF NOT EXISTS idx_ledger_target  ON ledger_transactions (target_account_id, created_at);

CREATE TABLE IF NOT EXISTS audit_logs (
  audit_id           INTEGER PRIMARY KEY AUTOINCREMENT,
  event_type         TEXT NOT NULL,                           -- e.g. LOGIN_SUCCESS, TRANSFER, ACCOUNT_FROZEN
  outcome            TEXT NOT NULL CHECK (outcome IN ('SUCCESS', 'FAILURE')),
  user_id            TEXT REFERENCES users (user_id),
  username_attempted TEXT,
  account_id         TEXT REFERENCES accounts (account_id),
  tx_id              TEXT REFERENCES ledger_transactions (tx_id),
  ip_address         TEXT,
  details            TEXT,                                    -- JSON text
  prev_hash          TEXT NOT NULL,
  entry_hash         TEXT NOT NULL UNIQUE,
  created_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_logs (created_at);
CREATE INDEX IF NOT EXISTS idx_audit_tx      ON audit_logs (tx_id);

-- ledger and audit are append-only
CREATE TRIGGER IF NOT EXISTS trg_ledger_no_update BEFORE UPDATE ON ledger_transactions
BEGIN SELECT RAISE(ABORT, 'ledger_transactions is append-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_ledger_no_delete BEFORE DELETE ON ledger_transactions
BEGIN SELECT RAISE(ABORT, 'ledger_transactions is append-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_audit_no_update BEFORE UPDATE ON audit_logs
BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END;
CREATE TRIGGER IF NOT EXISTS trg_audit_no_delete BEFORE DELETE ON audit_logs
BEGIN SELECT RAISE(ABORT, 'audit_logs is append-only'); END;
