# 5. RESTful API Contract (v1)

**Owner:** Larin — System Architect  
**Base URL:** `/api/v1`  
**Format:** JSON (UTF-8)  
**Authentication:** All endpoints except register, login, and MFA verification require `Authorization: Bearer <JWT>`. The access token expires after 1,800 seconds (30 minutes). MFA verification uses the temporary `mfa_token` returned by login or registration.  
**Money:** JSON strings with exactly two decimal places, for example `"250.00"`.  
**Error envelope:** `{ "error": { "code": "ERR_CODE", "message": "Human-readable explanation", "details": {} } }`

> Integration rule: the endpoint names, HTTP methods, role names, JSON field names and error codes below follow the team's shared rules. Where the team rules do not define a request or response schema, that gap is explicitly marked for confirmation with the responsible teammate rather than guessed.

## 5.1 Common rules

- The API is rooted at `/api/v1`; the Flask blueprints are registered with `url_prefix="/api/v1"`, so route declarations omit the prefix.
- JSON request bodies use `Content-Type: application/json`.
- JSON property names use `snake_case`.
- The backend must enforce authorization and ownership. Hiding a browser screen is not a security control.
- Money is stored as integer cents in the SQLite prototype and serialized as decimal strings with two digits after the decimal point.
- Money movement is atomic. A failed or unexpected transfer must not leave only one account updated.
- A `401 ERR_UNAUTHORIZED` from an authenticated request means the client clears its in-memory token and returns to Sign in.
- Authorization is deny-by-default.

## 5.2 Error catalogue

| HTTP | Code | Meaning |
|---:|---|---|
| 400 | `ERR_VALIDATION` | A field is missing or invalid. |
| 400 | `ERR_INVALID_AMOUNT` | Amount is less than or equal to zero, not numeric, or has more than two decimal places. |
| 400 | `ERR_SAME_ACCOUNT` | Transfer source and target are the same account. |
| 401 | `ERR_INVALID_CREDENTIALS` | User ID or password is incorrect. |
| 401 | `ERR_INVALID_MFA` | Six-digit MFA code is wrong or expired. |
| 401 | `ERR_UNAUTHORIZED` | Token is missing, invalid or expired. |
| 403 | `ERR_FORBIDDEN` | Wrong role or the requested account does not belong to the caller. |
| 403 | `ERR_ACCOUNT_LOCKED` | Account is locked after three failed logins. |
| 404 | `ERR_NOT_FOUND` | Account or user does not exist. |
| 409 | `ERR_INSUFFICIENT_FUNDS` | Operation would go below the permitted balance floor. |
| 409 | `ERR_ACCOUNT_INACTIVE` | Account is frozen or closed. |
| 409 | `ERR_DUPLICATE` | User ID or email is already registered. |
| 429 | `ERR_RATE_LIMITED` | Too many login attempts. |
| 500 | `ERR_INTERNAL` | Unexpected error; the transaction is rolled back and nothing changes. |

Every error response has this envelope:
```json
{
  "error": {
    "code": "ERR_INSUFFICIENT_FUNDS",
    "message": "This would take the balance below the permitted floor.",
    "details": { "available": "700.00" }
  }
}
```

## 5.3 Authentication endpoints

### POST `/auth/register`
- **Access:** Public.
- **Purpose:** Register a user and begin MFA enrollment.
- **Request:** The shared team rules specify the response but do not prescribe the registration request JSON. The registration screen collects `full_name`, `username`, `email`, `phone`, `password`, and `reg-confirm` (confirmation is client-side only). Confirm the exact server payload with Aryan before connecting this form.
- **201 Created:** `{ "user_id": "UUID", "mfa_secret": "BASE32_SECRET", "otpauth_uri": "otpauth://totp/...", "mfa_token": "TEMPORARY_MFA_TOKEN" }`.
- **Errors:** `400 ERR_VALIDATION`, `409 ERR_DUPLICATE`, `429 ERR_RATE_LIMITED`, `500 ERR_INTERNAL`.

### POST `/auth/login`
- **Access:** Public.
- **Request:** `{ "username": "customer", "password": "Customer2026!" }`.
- **200 OK:** `{ "mfa_required": true, "mfa_token": "TEMPORARY_MFA_TOKEN" }`.
- **Errors:** `400 ERR_VALIDATION`, `401 ERR_INVALID_CREDENTIALS`, `403 ERR_ACCOUNT_LOCKED`, `429 ERR_RATE_LIMITED`, `500 ERR_INTERNAL`.

### POST `/auth/mfa/verify`
- **Access:** Public endpoint; requires the temporary MFA token in `Authorization: Bearer <mfa_token>`.
- **Request:** `{ "code": "123456" }`.
- **200 OK:**
```json
{
  "access_token": "JWT",
  "token_type": "Bearer",
  "expires_in": 1800,
  "user": { "user_id": "UUID", "role": "CUSTOMER", "name": "Customer Name" }
}
```
- **Errors:** `400 ERR_VALIDATION`, `401 ERR_INVALID_MFA`, `401 ERR_UNAUTHORIZED`, `500 ERR_INTERNAL`.

### POST `/auth/logout`
- **Access:** Any authenticated role.
- **Request:** No body.
- **204 No Content:** No response body.
- **Errors:** `401 ERR_UNAUTHORIZED`, `500 ERR_INTERNAL`.

## 5.4 Customer account endpoints

### GET `/accounts/me`
- **Access:** `CUSTOMER`.
- **Request:** No body.
- **200 OK:** `{ "accounts": [Account] }`, where `Account` is defined in section 5.9.
- **Errors:** `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `500 ERR_INTERNAL`.

### POST `/accounts`
- **Access:** `CUSTOMER`.
- **Request:** `{ "type": "CURRENT" }` or `{ "type": "SAVINGS" }`.
- **201 Created:** One newly created `Account` object.
- **Errors:** `400 ERR_VALIDATION`, `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `500 ERR_INTERNAL`.

## 5.5 Money movement endpoints

### POST `/transactions/deposit`
- **Access:** `CUSTOMER`.
- **Request:** `{ "account_id": "UUID", "amount": "100.00" }`.
- **201 Created:** A transaction `Receipt` (section 5.9).
- **Errors:** `400 ERR_VALIDATION`, `400 ERR_INVALID_AMOUNT`, `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `404 ERR_NOT_FOUND`, `409 ERR_ACCOUNT_INACTIVE`, `500 ERR_INTERNAL`.

### POST `/transactions/withdraw`
- **Access:** `CUSTOMER`.
- **Request:** `{ "account_id": "UUID", "amount": "100.00" }`.
- **201 Created:** A transaction `Receipt` (section 5.9).
- **Errors:** `400 ERR_VALIDATION`, `400 ERR_INVALID_AMOUNT`, `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `404 ERR_NOT_FOUND`, `409 ERR_INSUFFICIENT_FUNDS`, `409 ERR_ACCOUNT_INACTIVE`, `500 ERR_INTERNAL`.

### POST `/transfers`
- **Access:** `CUSTOMER`.
- **Request:**

| Field | Type | Required | Rule |
|---|---|---:|---|
| `source_account_id` | string (UUID) | Yes | Must be the caller's own ACTIVE account. |
| `target_account_number` | string | Yes | Exactly 10 digits; target must be ACTIVE and not the source. |
| `amount` | string | Yes | Greater than zero; maximum two decimal places. |
| `description` | string | No | Maximum 80 characters. |

- **201 Created — receipt:**
```json
{
  "tx_id": "UUID",
  "type": "TRANSFER",
  "status": "COMPLETED",
  "amount": "600.00",
  "source_account_number": "1000000001",
  "target_account_number": "2000000001",
  "source_balance_after": "-400.00",
  "target_balance_after": "2100.00",
  "overdraft_used": true,
  "created_at": "2026-12-13T16:09:00Z"
}
```
- **Errors:** `400 ERR_INVALID_AMOUNT`, `400 ERR_VALIDATION`, `400 ERR_SAME_ACCOUNT`, `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `404 ERR_NOT_FOUND`, `409 ERR_INSUFFICIENT_FUNDS`, `409 ERR_ACCOUNT_INACTIVE`, `500 ERR_INTERNAL`.

### GET `/transactions/history`
- **Access:** `CUSTOMER`.
- **Query parameters:** `account_id`, `type`, `status`, `page`.
- **200 OK:** `{ "items": [], "page": 1, "page_size": 20, "total": 0 }`. The default page size and item properties must match Rako's implementation.
- **Errors:** `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `500 ERR_INTERNAL`.

## 5.6 Bank administrator endpoints

### GET `/admin/customers`
- **Access:** `BANK_ADMIN`.
- **Request:** No body.
- **200 OK:** `{ "customers": [] }`. Customer/account item properties must match Aryan's implementation.
- **Errors:** `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `500 ERR_INTERNAL`.

### POST `/admin/accounts/{id}/freeze`
- **Access:** `BANK_ADMIN`.
- **Path:** `id` is the account UUID.
- **Request:** `{ "reason": "Reason for freezing the account" }`.
- **200 OK:** Updated account/status result. Exact response properties are not specified in the shared endpoint list; confirm with Aryan.
- **Errors:** `400 ERR_VALIDATION`, `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `404 ERR_NOT_FOUND`, `409 ERR_ACCOUNT_INACTIVE`, `500 ERR_INTERNAL`.

### POST `/admin/accounts/{id}/unfreeze`
- **Access:** `BANK_ADMIN`.
- **Path:** `id` is the account UUID.
- **Request:** `{ "reason": "Reason for unfreezing the account" }`.
- **200 OK:** Updated account/status result. Exact response properties are not specified in the shared endpoint list; confirm with Aryan.
- **Errors:** `400 ERR_VALIDATION`, `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `404 ERR_NOT_FOUND`, `500 ERR_INTERNAL`.

### POST `/admin/users/{id}/unlock`
- **Access:** `BANK_ADMIN`.
- **Path:** `id` is the user UUID.
- **Request:** No body is specified in the shared endpoint list.
- **200 OK:** Success result; exact response properties are not specified in the shared endpoint list.
- **Errors:** `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `404 ERR_NOT_FOUND`, `500 ERR_INTERNAL`.

### GET `/admin/parameters`
- **Access:** `BANK_ADMIN`.
- **Request:** No body.
- **200 OK:** `{ "parameters": [] }`.
- **Errors:** `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `500 ERR_INTERNAL`.

### PUT `/admin/parameters/{type}`
- **Access:** `BANK_ADMIN`.
- **Path:** `type` is the account type (`CURRENT` or `SAVINGS`).
- **Request/response:** Exact fields are not specified in the shared endpoint list. Confirm with Aryan before wiring the form.
- **200 OK:** Updated parameter result.
- **Errors:** `400 ERR_VALIDATION`, `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `404 ERR_NOT_FOUND`, `500 ERR_INTERNAL`.

## 5.7 Auditor endpoints

### GET `/audit/logs`
- **Access:** `AUDITOR`.
- **Query parameters:** `from`, `to`, `tx_id`, `event_type`, `outcome`, `page`, `page_size`.
- **200 OK:** `{ "items": [], "page": 1, "page_size": 20, "total": 0 }`.
- **Errors:** `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `500 ERR_INTERNAL`.

### GET `/audit/verify`
- **Access:** `AUDITOR`.
- **Request:** No body.
- **200 OK:** `{ "valid": true, "entries": 0 }`, or `{ "valid": false, "broken_at_audit_id": 2 }`.
- **Errors:** `401 ERR_UNAUTHORIZED`, `403 ERR_FORBIDDEN`, `500 ERR_INTERNAL`.

## 5.8 Role-based access control

| Role | Permissions |
|---|---|
| `CUSTOMER` | View/open own accounts; deposit, withdraw, transfer; view own transaction history. |
| `BANK_ADMIN` | View customers; freeze/unfreeze accounts; unlock logins; change parameters. Cannot move money or read audit logs. |
| `AUDITOR` | Read/filter audit logs and verify the hash chain. Read-only. |

The administrator cannot read audit logs because of **separation of duties**: an administrator must not be able to hide their own actions. The backend enforces this deny-by-default policy.

## 5.9 Shared JSON objects

**Account**
```json
{
  "account_id": "UUID",
  "account_number": "1000000001",
  "type": "CURRENT",
  "status": "ACTIVE",
  "balance": "200.00",
  "overdraft_limit": "500.00",
  "minimum_balance": "0.00",
  "floor": "-500.00",
  "available": "700.00",
  "interest_rate": "0.00"
}
```

**Receipt**
```json
{
  "tx_id": "UUID",
  "type": "TRANSFER",
  "status": "COMPLETED",
  "amount": "600.00",
  "source_account_number": "1000000001",
  "target_account_number": "2000000001",
  "source_balance_after": "-400.00",
  "target_balance_after": "2100.00",
  "overdraft_used": true,
  "created_at": "2026-12-13T16:09:00Z"
}
```

## 5.10 Integration sequence

1. Register: `POST /auth/register` (only when creating a new user).
2. Login: `POST /auth/login` to receive the temporary `mfa_token`.
3. Verify MFA: `POST /auth/mfa/verify` to receive the 30-minute `access_token`.
4. Load accounts: `GET /accounts/me`.
5. Perform a transfer: `POST /transfers`.
6. Load transaction history: `GET /transactions/history`.

The frontend stores the access token in a JavaScript variable only. It must never write the token to `localStorage`, `sessionStorage`, cookies, or other persistent browser storage.
