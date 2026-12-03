# 5. Security Architecture

This section describes how the system protects customer accounts and data in transit. It covers transport encryption, password hashing, multi-factor authentication, session management, and request filtering. Role-based access control, database encryption and audit logging are described in their own sections.

## Security layers

Security is built in layers, so that if one control fails, the others still protect the system (defense in depth).

| Layer | Controls |
|---|---|
| Network edge | TLS 1.3, Web Application Firewall (WAF), rate limiting (all at the API Gateway) |
| Authentication | BCrypt password hashing, MFA, account lockout |
| Session | JWT in an HttpOnly, Secure, SameSite=Strict cookie, 30-minute expiry |
| Application | JWT checked on every request; role-based access control (see Haima's section) |
| Data | Database encryption (see Hazhan's section); audit logs (see Raz's section) |

## Transport encryption (TLS 1.3)

- **What:** TLS 1.3 encrypts all traffic between the user's browser and the system.
- **Where:** At the API Gateway, which is the only entry point into the system.
- **Setting:** Only TLS 1.3 is accepted. Older versions (TLS 1.2 and below, SSL) and plain HTTP are refused. HTTPS is also used between internal services inside the private network, so traffic is never sent unencrypted.
- **Why:** Nobody on the network can read or change the data on its way (passwords, codes, personal information).

## Password hashing (BCrypt)

- **What:** Passwords are turned into a one-way hash with BCrypt. Only the hash is stored.
- **Where:** In the Authentication module, when a user registers, changes a password, or logs in.
- **Setting:** Cost factor 12. Passwords are never stored or written to logs in plain text. BCrypt adds a random salt to each password, so two users with the same password get different hashes.
- **Why:** If the database is stolen, the attacker does not get the real passwords. The cost factor makes each guess slow, so cracking the hashes is very expensive.

## Multi-factor authentication

- **What:** A second proof of identity after the password.
- **Where:** In the Authentication module, right after the BCrypt check succeeds.
- **Setting:** A 6-digit one-time code from an authenticator app, valid for 30 seconds.
- **Why:** A stolen or guessed password alone is not enough to log in. The attacker would also need the user's phone.

### Account lockout

- **Setting:** 3 wrong passwords within 5 minutes lock the account for 15 minutes.
- **Why:** This stops password guessing against a single account. It works together with rate limiting, which limits guessing per IP address (see below).

## Session management (JWT)

- **What:** After a successful login, the system issues a JSON Web Token (JWT) that proves who the user is.
- **Where:** Created by the Authentication module and checked on every request.
- **Setting:**
  - The token is signed, so it cannot be changed without the server noticing.
  - It contains the user ID, the role, and an expiry time of 30 minutes.
  - It is stored in a cookie with **HttpOnly**, **Secure** and **SameSite=Strict**.
- **Why:** Each flag protects against a different attack:
  - HttpOnly: JavaScript in the browser cannot read the cookie, so a cross-site scripting attack cannot steal the token. This is why the token is not kept in localStorage or sessionStorage, which scripts can read.
  - Secure: the cookie is only sent over HTTPS.
  - SameSite=Strict: the cookie is not sent with requests started from other websites, which reduces cross-site request forgery.
  - The short 30-minute expiry limits the damage if a token is ever misused.

## Web Application Firewall and rate limiting

### Web Application Firewall (WAF)

- **What:** A filter that inspects each incoming request.
- **Where:** At the API Gateway, before the request reaches the application.
- **Setting:** Blocks known attack patterns such as SQL injection and cross-site scripting (XSS).
- **Why:** Malicious requests are stopped at the edge and never reach the application code.

### Rate limiting

- **What:** A limit on how many requests one client can send.
- **Where:** At the API Gateway.
- **Setting:** Maximum 120 requests per minute per IP address. Maximum 30 login attempts per 15 minutes per IP address.
- **Why:** Stops flooding (denial of service) and brute-force login attempts. Rate limiting works per IP, while account lockout works per account, so an attacker is limited both ways.

## Static Application Security Testing (SAST) – SonarQube

- **What:** SonarQube is a static code analysis tool that examines source code to identify potential security vulnerabilities, bugs, security hotspots, and code quality issues without executing the application.
- **Where:** Integrated into the CI/CD pipeline during the development process.
- **Setting:** Every code update pushed to the GitHub repository is analyzed by SonarQube. The Quality Gate checks whether the code meets the defined security and quality standards.
- **Why:** It helps developers detect and fix security problems early, before the application is deployed.

## Dynamic Application Security Testing (DAST) – OWASP ZAP

- **What:** OWASP ZAP is a dynamic security testing tool that scans a running web application to identify potential security vulnerabilities.
- **Where:** Integrated into the CI/CD pipeline during the testing stage, after the application is deployed to a test environment.
- **Setting:** ZAP performs automated security scans, including passive scanning and active scanning, to identify vulnerabilities such as Cross-Site Scripting (XSS), SQL Injection indicators, and missing security headers.
- **Why:** It helps identify security weaknesses in the running application that may not be detected through source code analysis alone.

## Secret Detection – Gitleaks

- **What:** Gitleaks is a security tool that scans source code repositories and Git history to detect exposed secrets, such as API keys, passwords, access tokens, and database credentials.
- **Where:** Integrated into the Git workflow and CI/CD pipeline, especially during code commits and before merging changes into the main branch.
- **Setting:** Gitleaks scans committed files and repository history for sensitive information. If exposed secrets are detected, the pipeline can be configured to fail and prevent the code from being merged or deployed.
- **Why:** It prevents developers from accidentally exposing sensitive credentials in public or private repositories and reduces the risk of unauthorized access to system resources.


## Login flow

1. The user opens the site over HTTPS (TLS 1.3). The API Gateway checks the WAF rules and the rate limits.
2. The user sends their email and password to the Authentication module.
3. The system compares the password with the stored hash using BCrypt (cost 12). If it is wrong, the failed attempt is counted. After 3 failures within 5 minutes, the account is locked for 15 minutes.
4. If the password is correct, the system asks for the 6-digit MFA code from the authenticator app (valid 30 seconds).
5. If the code is correct, the system issues a signed JWT (user ID, role, 30-minute expiry) and sets it in an HttpOnly, Secure, SameSite=Strict cookie.
6. On every later request, the API Gateway and application check the JWT signature and expiry. If the token is missing, invalid or expired, the request is rejected and the user must log in again.
7. During development, SonarQube analyzes the source code to detect potential security vulnerabilities and code quality issues before deployment.
8. After deployment to the testing environment, OWASP ZAP scans the running application to identify potential runtime security vulnerabilities. Security findings are reviewed and fixed before production release.


## Summary table

| Control | Where | Setting | Why |
|---|---|---|---|
| TLS 1.3 | API Gateway | Only TLS 1.3 accepted; older versions and plain HTTP refused; HTTPS also inside the private network | Nobody can read or change data on the way |
| BCrypt | Authentication module | Cost factor 12; passwords never stored or logged in plain text | A stolen database does not reveal passwords |
| MFA | Authentication module | After the password, a 6-digit code from an authenticator app, valid 30 seconds | A stolen password alone is not enough |
| Account lockout | Authentication module | 3 wrong passwords within 5 minutes → locked 15 minutes | Stops password guessing |
| JWT session | Authentication module + every request | Signed token with user ID, role and expiry (30 min); stored in an HttpOnly, Secure, SameSite=Strict cookie | Browser scripts cannot steal it |
| WAF | API Gateway | Blocks known attacks like SQL injection and cross-site scripting | Bad requests never reach the app |
| Rate limiting | API Gateway | Max 120 requests/minute per IP; max 30 login attempts per 15 minutes per IP | Stops flooding and brute force |
| SonarQube (SAST) | CI/CD pipeline | Automated source code analysis and Quality Gate | Detects security vulnerabilities, bugs, and code quality issues before deployment |
| OWASP ZAP (DAST) | Testing environment | Automated passive and active security scanning | Detects potential vulnerabilities in the running application |
| Gitleaks | Git workflow + CI/CD pipeline | Scans commits, files, and Git history for exposed secrets | Prevents accidental exposure of API keys, passwords, access tokens, and database credentials |

