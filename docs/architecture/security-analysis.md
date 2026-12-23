# Security analysis (STRIDE)

Based on a reading of the code and an automated end-to-end run. It is not a penetration test.

## Assets and trust boundaries
Assets: money and ledger, passwords, TOTP secrets, card numbers, session cookies, backups, server secrets.
Boundaries: internet to Caddy; Docker network to MongoDB; administrator to customer data; CI/CD to production.

## Threats and controls
| STRIDE | Threat | Control in the code |
|---|---|---|
| Spoofing | Password guessing | bcrypt cost 12, lock after 3 failures in 5 min, rate limit, mandatory TOTP, optional passkey |
| Spoofing | Reset-link theft | Random token, only its hash stored, 15 min, single use, sent in the URL fragment |
| Tampering | Changing ledger history | Updates/deletes refused by the model, SHA-256 hash chain, verify endpoint |
| Tampering | Race condition overdraws an account | Balance floor re-checked inside the transaction |
| Tampering | NoSQL / CSV injection | `$` and `.` keys removed, input validation, CSV cells escaped |
| Repudiation | User denies an action | Audit records with IP; auditor role |
| Information disclosure | Traffic interception | TLS 1.3, HSTS, Secure cookie (production override) |
| Information disclosure | Database theft | TOTP secrets and card numbers AES-256-GCM; backups AES-256; no published DB port |
| Denial of service | Request flooding | 120 requests/min per IP, stricter on sign-in, 10 kB body limit |
| Elevation of privilege | Customer uses admin functions | Server-side role checks; queries are filtered by the session user |

## Remaining risks (not fixed)
| # | Risk | Severity | Suggested fix |
|---|---|---|---|
| R1 | Wrong TOTP codes do not count toward the account lock | High | Count them in the same lockout counter |
| R2 | A TOTP code can be reused within its 30 s step | Medium | Store the last accepted step per user |
| R3 | Sessions stay valid after sign-out (if copied), password change or reset | Medium | Token version on the user, checked per request |
| R4 | Face ID can be added or removed with only a session cookie | Medium | Ask for password and TOTP again |
| R5 | Registration reveals whether an e-mail already exists | Low | Same reply, confirm by e-mail |
| R6 | Backups stay on the same server | Medium | Copy to separate storage |
| R7 | Audit collection is not append-only; audit write errors are ignored | Low | Protect it like the ledger; log failures |
| R8 | No monitoring alerts (Prometheus targets a node-exporter that Compose does not run) | Low | Add the exporter and alert rules |

## Dependencies
On 21 December 2026 `npm audit` reported no known vulnerabilities for server and client after upgrading `mongoose`, `nodemailer` and `@simplewebauthn/server`. Jenkins repeats the check on every build.
