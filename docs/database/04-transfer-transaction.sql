-- =============================================================================
-- docs/database/04-transfer-transaction.sql
-- SCMP 401 - Milestone 3 - Atomic funds transfer (PostgreSQL).  Author: Hazhan
--
-- Run AFTER 03-schema.sql.  Needs PostgreSQL 13+ and psql.
--
--   PART 0  audit.append_entry()          helper: adds one hash-chained audit row
--   PART 1  the plain transaction script  BEGIN, SELECT ... FOR UPDATE, check, COMMIT / ROLLBACK
--   PART 2  transactions.transfer_funds() the same logic as one PL/pgSQL function
--
-- Load the functions only:
--   psql -v ON_ERROR_STOP=1 -d bank -f 04-transfer-transaction.sql
-- Run the PART 1 script for one transfer (pass all four variables, UUIDs without quotes):
--   psql -d bank -v source_id=<uuid> -v target_id=<uuid> -v amount=300.00 -v user_id=<uuid> \
--        -f 04-transfer-transaction.sql
-- Without -v source_id=... PART 1 is skipped.
-- =============================================================================

\set ON_ERROR_STOP on

-- =============================================================================
-- PART 0 - helper: append one row to the audit hash chain
--   entry_hash = SHA-256( prev_hash | event | outcome | user | name | account | tx | ip | details | time )
--   The first row uses 64 zeros as prev_hash.  The advisory lock lets only ONE
--   transaction extend the chain at a time, so two transfers can never both
--   read the same prev_hash and fork the chain.
--   (The prototype's audit.py defines its own hash text for SQLite; this is the PostgreSQL version.)
-- =============================================================================
CREATE OR REPLACE FUNCTION audit.append_entry(
  p_event_type         TEXT,
  p_outcome            TEXT,
  p_user_id            UUID,
  p_username_attempted TEXT,
  p_account_id         UUID,
  p_tx_id              UUID,
  p_ip                 TEXT,
  p_details            TEXT
) RETURNS BIGINT AS $$
DECLARE
  v_prev CHAR(64);
  v_now  TIMESTAMPTZ := clock_timestamp();
  v_hash CHAR(64);
  v_id   BIGINT;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtext('audit.audit_logs'));

  SELECT l.entry_hash INTO v_prev FROM audit.audit_logs l ORDER BY l.audit_id DESC LIMIT 1;
  v_prev := COALESCE(v_prev, repeat('0', 64));

  v_hash := encode(sha256(convert_to(concat_ws('|',
              v_prev, p_event_type, p_outcome,
              COALESCE(p_user_id::text, ''), COALESCE(p_username_attempted, ''),
              COALESCE(p_account_id::text, ''), COALESCE(p_tx_id::text, ''),
              COALESCE(p_ip, ''), COALESCE(p_details, ''),
              to_char(v_now AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.MS"Z"')
            ), 'UTF8')), 'hex');

  INSERT INTO audit.audit_logs
    (event_type, outcome, user_id, username_attempted, account_id, tx_id,
     ip_address, details, prev_hash, entry_hash, created_at)
  VALUES
    (p_event_type, p_outcome, p_user_id, p_username_attempted, p_account_id, p_tx_id,
     p_ip, p_details, v_prev, v_hash, v_now)
  RETURNING audit_id INTO v_id;

  RETURN v_id;
END; $$ LANGUAGE plpgsql;


-- =============================================================================
-- PART 1 - the plain script (the one the brief asks for)
--   :'source_id' :'target_id' :'user_id' :'amount' are psql variables (see top of file).
-- =============================================================================
\if :{?source_id}

BEGIN TRANSACTION ISOLATION LEVEL READ COMMITTED;

-- 1. Lock both rows, always in the same order (smaller account_id first) to avoid deadlocks.
--    A second transfer touching either account WAITS here until we COMMIT or ROLLBACK.
SELECT account_id, balance, overdraft_limit, type_code, status
FROM accounts.accounts
WHERE account_id IN (:'source_id'::uuid, :'target_id'::uuid)
ORDER BY account_id
FOR UPDATE;

-- 2. Automated checks (on the locked, up-to-date rows):
--    amount > 0 with max 2 decimals; source <> target; caller owns the source; both ACTIVE;
--    floor = -overdraft_limit (CURRENT) or +min_balance (SAVINGS);
--    allowed only if  balance - amount >= floor.
SELECT COALESCE((
  SELECT :'source_id'::uuid <> :'target_id'::uuid
     AND :'amount'::numeric > 0
     AND :'amount'::numeric = round(:'amount'::numeric, 2)
     AND s.user_id = :'user_id'::uuid
     AND s.status = 'ACTIVE' AND t.status = 'ACTIVE'
     AND s.balance - :'amount'::numeric >=
         CASE WHEN s.type_code = 'SAVINGS' THEN ty.min_balance ELSE -s.overdraft_limit END
  FROM accounts.accounts s
  JOIN accounts.account_types ty ON ty.type_code = s.type_code
  JOIN accounts.accounts t       ON t.account_id = :'target_id'::uuid
  WHERE s.account_id = :'source_id'::uuid
), FALSE) AS transfer_ok \gset

\if :transfer_ok
  -- 3. Move the money
  UPDATE accounts.accounts SET balance = balance - :'amount'::numeric WHERE account_id = :'source_id'::uuid;
  UPDATE accounts.accounts SET balance = balance + :'amount'::numeric WHERE account_id = :'target_id'::uuid;

  -- 4. Ledger + audit in the SAME transaction
  INSERT INTO transactions.ledger_transactions
    (tx_type, status, source_account_id, target_account_id, amount,
     source_balance_after, target_balance_after, description, initiated_by)
  SELECT 'TRANSFER', 'COMPLETED', s.account_id, t.account_id, :'amount'::numeric,
         s.balance, t.balance, 'Transfer', :'user_id'::uuid
  FROM accounts.accounts s, accounts.accounts t
  WHERE s.account_id = :'source_id'::uuid AND t.account_id = :'target_id'::uuid
  RETURNING tx_id AS new_tx_id \gset

  SELECT audit.append_entry('TRANSFER', 'SUCCESS', :'user_id'::uuid, NULL, :'source_id'::uuid,
                            :'new_tx_id'::uuid, NULL,
                            jsonb_build_object('amount', :'amount'::numeric)::text);

  COMMIT;
  \echo 'TRANSFER COMPLETED, tx_id =' :new_tx_id
\else
  -- On ANY failed check: ROLLBACK -> balances, ledger and audit stay exactly as before.
  ROLLBACK;
  \echo 'TRANSFER REJECTED (e.g. ERR_INSUFFICIENT_FUNDS) - ROLLBACK done, nothing changed'
  -- The failed attempt itself is still worth auditing (a separate, tiny transaction).
  SELECT audit.append_entry('TRANSFER', 'FAILURE', :'user_id'::uuid, NULL,
                            (SELECT a.account_id FROM accounts.accounts a WHERE a.account_id = :'source_id'::uuid),
                            NULL, NULL,
                            jsonb_build_object('amount', :'amount'::numeric)::text);
\endif

\endif


-- =============================================================================
-- PART 2 - the same logic as ONE function:  transactions.transfer_funds(source, target, amount, user)
--
-- Returns one row:  o_tx_id, o_status, o_failure_code, o_source_balance_after, o_target_balance_after
--
--  * Malformed requests (bad amount, same account, unknown account, not your account)
--    RAISE EXCEPTION 'ERR_...'.  Nothing was changed.
--  * Valid request but business rule fails (frozen/closed account, below the floor):
--    the money is NOT moved; a FAILED ledger row and a FAILURE audit row are written;
--    the function returns o_status = 'FAILED' with the error code.
--  * Success: both balances, the COMPLETED ledger row and the audit row are saved together.
--
--  About ROLLBACK: PL/pgSQL cannot run the ROLLBACK command.  Raising an exception does
--  the same job: PostgreSQL undoes EVERYTHING the function did.  The EXCEPTION block
--  below makes that explicit (it re-raises, so the caller sees the error and the whole
--  transaction is rolled back).
--  Call it inside the caller's transaction:  BEGIN; SELECT * FROM transactions.transfer_funds(...); COMMIT;
-- =============================================================================
CREATE OR REPLACE FUNCTION transactions.transfer_funds(
  p_source_id   UUID,
  p_target_id   UUID,
  p_amount      NUMERIC,
  p_user_id     UUID,
  p_description TEXT DEFAULT NULL
) RETURNS TABLE (
  o_tx_id                UUID,
  o_status               VARCHAR,
  o_failure_code         VARCHAR,
  o_source_balance_after NUMERIC,
  o_target_balance_after NUMERIC
) AS $$
DECLARE
  v_src   accounts.accounts%ROWTYPE;
  v_tgt   accounts.accounts%ROWTYPE;
  v_min   DECIMAL(15,2);
  v_floor DECIMAL(15,2);
  v_tx    UUID := gen_random_uuid();
  v_fail  VARCHAR(30);
BEGIN
  -- 0. Input checks (nothing is locked yet)
  IF p_amount IS NULL OR p_amount <= 0 OR p_amount <> round(p_amount, 2) THEN
    RAISE EXCEPTION 'ERR_INVALID_AMOUNT';
  END IF;
  IF p_source_id = p_target_id THEN
    RAISE EXCEPTION 'ERR_SAME_ACCOUNT';
  END IF;

  -- 1. Lock BOTH rows, always smaller account_id first -> two opposite transfers cannot deadlock.
  PERFORM 1 FROM accounts.accounts a
   WHERE a.account_id IN (p_source_id, p_target_id)
   ORDER BY a.account_id
   FOR UPDATE;

  -- Read the rows AFTER the lock, so the balances are the latest committed ones.
  SELECT * INTO v_src FROM accounts.accounts a WHERE a.account_id = p_source_id;
  SELECT * INTO v_tgt FROM accounts.accounts a WHERE a.account_id = p_target_id;

  IF v_src.account_id IS NULL OR v_tgt.account_id IS NULL THEN
    RAISE EXCEPTION 'ERR_NOT_FOUND';
  END IF;
  IF v_src.user_id <> p_user_id THEN
    RAISE EXCEPTION 'ERR_FORBIDDEN';
  END IF;

  -- 2. Automated checks
  IF v_src.status <> 'ACTIVE' OR v_tgt.status <> 'ACTIVE' THEN
    v_fail := 'ERR_ACCOUNT_INACTIVE';
  ELSE
    SELECT t.min_balance INTO v_min FROM accounts.account_types t WHERE t.type_code = v_src.type_code;
    v_floor := CASE WHEN v_src.type_code = 'SAVINGS' THEN v_min ELSE -v_src.overdraft_limit END;
    IF v_src.balance - p_amount < v_floor THEN
      v_fail := 'ERR_INSUFFICIENT_FUNDS';
    END IF;
  END IF;

  IF v_fail IS NOT NULL THEN
    -- Rejected: balances untouched; keep the evidence (FAILED ledger row + FAILURE audit row).
    INSERT INTO transactions.ledger_transactions
      (tx_id, tx_type, status, source_account_id, target_account_id, amount,
       description, failure_code, initiated_by)
    VALUES
      (v_tx, 'TRANSFER', 'FAILED', p_source_id, p_target_id, p_amount,
       p_description, v_fail, p_user_id);
    PERFORM audit.append_entry('TRANSFER', 'FAILURE', p_user_id, NULL, p_source_id, v_tx, NULL,
                               jsonb_build_object('amount', p_amount, 'failure_code', v_fail)::text);
    RETURN QUERY SELECT v_tx, 'FAILED'::varchar, v_fail::varchar, NULL::numeric, NULL::numeric;
    RETURN;
  END IF;

  -- 3. Move the money
  UPDATE accounts.accounts SET balance = balance - p_amount WHERE account_id = p_source_id;
  UPDATE accounts.accounts SET balance = balance + p_amount WHERE account_id = p_target_id;

  -- 4. Ledger + audit in the same transaction
  INSERT INTO transactions.ledger_transactions
    (tx_id, tx_type, status, source_account_id, target_account_id, amount,
     source_balance_after, target_balance_after, description, initiated_by)
  VALUES
    (v_tx, 'TRANSFER', 'COMPLETED', p_source_id, p_target_id, p_amount,
     v_src.balance - p_amount, v_tgt.balance + p_amount, p_description, p_user_id);
  PERFORM audit.append_entry('TRANSFER', 'SUCCESS', p_user_id, NULL, p_source_id, v_tx, NULL,
                             jsonb_build_object('amount', p_amount)::text);

  RETURN QUERY SELECT v_tx, 'COMPLETED'::varchar, NULL::varchar,
                      (v_src.balance - p_amount)::numeric, (v_tgt.balance + p_amount)::numeric;

EXCEPTION WHEN OTHERS THEN
  -- Any error (our ERR_ codes, a CHECK violation, a deadlock...) lands here.
  -- Re-raising makes PostgreSQL ROLLBACK every change this function made.
  RAISE;
END; $$ LANGUAGE plpgsql;

-- Example (inside the caller's transaction):
--   BEGIN;
--   SELECT * FROM transactions.transfer_funds('<source uuid>', '<target uuid>', 300.00, '<user uuid>', 'Rent');
--   COMMIT;
