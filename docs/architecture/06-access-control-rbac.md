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
