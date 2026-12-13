-- =============================================================================
-- docs/database/03-schema.sql
-- SCMP 401 - Milestone 3 - Secure Web-Based Banking System
-- PostgreSQL (production) schema.  Author: Hazhan (Database Lead)
--
-- Money is DECIMAL(15,2) here.  The SQLite prototype (prototype/schema.sql)
-- stores whole cents in INTEGER columns ending in _cents; same design, other type.
--
-- Run once on an empty database:   psql -v ON_ERROR_STOP=1 -f 03-schema.sql
-- Needs PostgreSQL 13+ (gen_random_uuid() and sha256() are built in).
-- =============================================================================

BEGIN;

-- One schema per module of the Modular Monolith -------------------------------
CREATE SCHEMA auth;          -- users, credentials, MFA, lockout
CREATE SCHEMA accounts;      -- account types and accounts
CREATE SCHEMA transactions;  -- the money ledger
CREATE SCHEMA audit;         -- tamper-evident audit trail

-- -----------------------------------------------------------------------------
-- auth.users
-- -----------------------------------------------------------------------------
CREATE TABLE auth.users (
  user_id            UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
  username           VARCHAR(50)  NOT NULL UNIQUE,
  full_name          VARCHAR(100) NOT NULL,
  email              VARCHAR(254) NOT NULL UNIQUE,
  phone              VARCHAR(20),
  password_hash      VARCHAR(100) NOT NULL,                 -- BCrypt (cost 12), never the password
  mfa_secret         VARCHAR(64)  NOT NULL,                 -- Base32 TOTP secret (encrypt at application level)
  mfa_enrolled       BOOLEAN      NOT NULL DEFAULT FALSE,
  role               VARCHAR(10)  NOT NULL DEFAULT 'CUSTOMER'
                       CHECK (role IN ('CUSTOMER', 'BANK_ADMIN', 'AUDITOR')),
  status             VARCHAR(10)  NOT NULL DEFAULT 'ACTIVE'
                       CHECK (status IN ('ACTIVE', 'LOCKED', 'DISABLED')),
  failed_login_count INTEGER      NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
  first_failed_at    TIMESTAMPTZ,                           -- start of the 5-minute failure window
  locked_until       TIMESTAMPTZ,                           -- set to now() + 15 min after 3 failures
  created_at         TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- accounts.account_types  (parameters that depend on the TYPE, not on the account -> 3NF)
-- -----------------------------------------------------------------------------
CREATE TABLE accounts.account_types (
  type_code            VARCHAR(10)   PRIMARY KEY CHECK (type_code IN ('CURRENT', 'SAVINGS')),
  display_name         VARCHAR(50)   NOT NULL,
  default_overdraft    DECIMAL(15,2) NOT NULL CHECK (default_overdraft BETWEEN 0 AND 500),
  min_balance          DECIMAL(15,2) NOT NULL CHECK (min_balance >= 0),
  annual_interest_rate DECIMAL(5,4)  NOT NULL CHECK (annual_interest_rate BETWEEN 0 AND 0.2000),  -- 0.0250 = 2.5 %
  updated_at           TIMESTAMPTZ,
  updated_by           UUID REFERENCES auth.users(user_id),
  CHECK (type_code = 'CURRENT' OR default_overdraft = 0)
);

-- -----------------------------------------------------------------------------
-- accounts.accounts
-- -----------------------------------------------------------------------------
CREATE TABLE accounts.accounts (
  account_id      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  account_number  CHAR(10) NOT NULL UNIQUE CHECK (account_number ~ '^[0-9]{10}$'),
  user_id         UUID NOT NULL REFERENCES auth.users(user_id),
  type_code       VARCHAR(10) NOT NULL REFERENCES accounts.account_types(type_code),
  balance         DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  overdraft_limit DECIMAL(15,2) NOT NULL DEFAULT 0.00 CHECK (overdraft_limit BETWEEN 0 AND 500),
  currency        CHAR(3) NOT NULL DEFAULT 'USD',
  status          VARCHAR(10) NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','FROZEN','CLOSED')),
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (balance + overdraft_limit >= 0.00),
  CHECK (type_code = 'CURRENT' OR overdraft_limit = 0)
);
CREATE INDEX idx_accounts_user ON accounts.accounts(user_id);

-- -----------------------------------------------------------------------------
-- transactions.ledger_transactions  (associative entity: accounts M:N accounts)
-- -----------------------------------------------------------------------------
CREATE TABLE transactions.ledger_transactions (
  tx_id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  tx_type              VARCHAR(10) NOT NULL CHECK (tx_type IN ('DEPOSIT', 'WITHDRAWAL', 'TRANSFER', 'INTEREST')),
  status               VARCHAR(10) NOT NULL CHECK (status IN ('PENDING', 'COMPLETED', 'FAILED')),
  source_account_id    UUID REFERENCES accounts.accounts(account_id),   -- NULL for DEPOSIT / INTEREST
  target_account_id    UUID REFERENCES accounts.accounts(account_id),   -- NULL for WITHDRAWAL
  amount               DECIMAL(15,2) NOT NULL CHECK (amount > 0),
  source_balance_after DECIMAL(15,2),
  target_balance_after DECIMAL(15,2),
  description          VARCHAR(200),
  failure_code         VARCHAR(30),                                     -- e.g. ERR_INSUFFICIENT_FUNDS when FAILED
  initiated_by         UUID NOT NULL REFERENCES auth.users(user_id),
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (source_account_id IS NULL OR target_account_id IS NULL OR source_account_id <> target_account_id),
  CHECK (status <> 'FAILED' OR failure_code IS NOT NULL)
);
CREATE INDEX idx_ledger_source ON transactions.ledger_transactions(source_account_id, created_at);
CREATE INDEX idx_ledger_target ON transactions.ledger_transactions(target_account_id, created_at);

-- -----------------------------------------------------------------------------
-- audit.audit_logs  (hash chain: each row stores the hash of the previous row)
-- -----------------------------------------------------------------------------
CREATE TABLE audit.audit_logs (
  audit_id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  event_type         VARCHAR(50) NOT NULL,                              -- e.g. LOGIN_SUCCESS, TRANSFER, ACCOUNT_FROZEN
  outcome            VARCHAR(7)  NOT NULL CHECK (outcome IN ('SUCCESS', 'FAILURE')),
  user_id            UUID REFERENCES auth.users(user_id),
  username_attempted VARCHAR(50),
  account_id         UUID REFERENCES accounts.accounts(account_id),
  tx_id              UUID REFERENCES transactions.ledger_transactions(tx_id),
  ip_address         VARCHAR(45),                                       -- text on purpose: the hashed text must not change
  details            TEXT,                                              -- JSON text (TEXT, not JSONB, so the hashed bytes never change)
  prev_hash          CHAR(64) NOT NULL,
  entry_hash         CHAR(64) NOT NULL UNIQUE,
  created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_created ON audit.audit_logs(created_at);
CREATE INDEX idx_audit_tx      ON audit.audit_logs(tx_id);

-- -----------------------------------------------------------------------------
-- Ledger and audit are APPEND-ONLY: no UPDATE, no DELETE, no TRUNCATE.
-- A mistake is fixed by adding a new (correcting) row, never by editing history.
-- That is why a ledger row is inserted with its FINAL status (COMPLETED or FAILED).
-- -----------------------------------------------------------------------------
CREATE FUNCTION audit.block_change() RETURNS trigger AS $$
BEGIN RAISE EXCEPTION '% is append-only', TG_TABLE_NAME; END; $$ LANGUAGE plpgsql;

CREATE TRIGGER ledger_append_only BEFORE UPDATE OR DELETE ON transactions.ledger_transactions
  FOR EACH ROW EXECUTE FUNCTION audit.block_change();
CREATE TRIGGER ledger_no_truncate BEFORE TRUNCATE ON transactions.ledger_transactions
  FOR EACH STATEMENT EXECUTE FUNCTION audit.block_change();

CREATE TRIGGER audit_append_only BEFORE UPDATE OR DELETE ON audit.audit_logs
  FOR EACH ROW EXECUTE FUNCTION audit.block_change();
CREATE TRIGGER audit_no_truncate BEFORE TRUNCATE ON audit.audit_logs
  FOR EACH STATEMENT EXECUTE FUNCTION audit.block_change();

-- -----------------------------------------------------------------------------
-- Reference data: the two account types (values from the SRS)
-- -----------------------------------------------------------------------------
INSERT INTO accounts.account_types
  (type_code, display_name,      default_overdraft, min_balance, annual_interest_rate) VALUES
  ('CURRENT', 'Current Account', 500.00,             0.00,        0.0000),
  ('SAVINGS', 'Savings Account', 0.00,               100.00,      0.0250);

COMMIT;
