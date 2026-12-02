# 6. Role-Based Access Control (RBAC)

Role-Based Access Control (RBAC) means that every user has a role, and each role is only allowed to do certain things. This is the Application layer of the security architecture described in section 1.5 of `01-pattern-rationale.md`.

## Roles

| Role | Who it is |
|---|---|
| Customer | A bank customer using their own accounts |
| Bank Administrator | Bank staff who manage accounts, for example freezing an account |
| Auditor | Staff who check the audit logs, read-only |

## Permission matrix

| Action | Customer | Bank Administrator | Auditor |
|---|---|---|---|
| Log in | ✔ | ✔ | ✔ |
| Open an account | ✔ (for themselves) | ✔ | ✘ |
| See balance | ✔ (own accounts only) | ✔ | ✘ |
| Deposit | ✔ (own accounts only) | ✘ | ✘ |
| Withdraw | ✔ (own accounts only) | ✘ | ✘ |
| Freeze / unfreeze an account | ✘ | ✔ | ✘ |
| Read audit logs | ✘ | ✘ | ✔ |
| Change or delete audit logs | ✘ | ✘ | ✘ (nobody can) |

## Where access is checked

- When a user logs in and passes MFA, the system issues a signed JWT session token. The user's role is stored inside this token.
- Every module checks the role in the token before doing anything.
- For customers, the module also checks that the account belongs to them. A customer therefore cannot see or change someone else's account by editing the account number in a request.
- Both checks must pass. If either one fails, the request is refused.

## User interface and access control

- The web page hides the buttons that a role cannot use. For example, a customer never sees "Freeze account". This keeps the interface simple and avoids mistakes.
- Hiding a button is not security. Someone could send a request to the server without using the page, so the server checks the role and the account ownership on every request.

## Principles: least privilege and deny by default

- **Least privilege:** each role gets only the permissions it needs for its job.
- **Deny by default:** if an action is not listed in the permission matrix, it is not allowed.
- Audit logs cannot be changed or deleted by any role. The data layer also enforces this, because the audit table accepts inserts only (see section 1.5 and `05-security.md`).
