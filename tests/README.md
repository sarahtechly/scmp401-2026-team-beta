# tests

Automated test suites for the planned test classes in the traceability matrix (`docs/SRS.md`, Section 7).
They use Node's built-in test runner and in-memory stand-ins for MongoDB, so no database is needed.

| Test file (`tests/unit/`) | Requirements |
|---|---|
| `AuthenticationTest.test.js` | UR-1 · SR-1.1 to SR-1.4 |
| `AccountCreationTest.test.js` | UR-2 · SR-2.4 |
| `AccountRulesTest.test.js` | UR-2 · SR-2.1 to SR-2.3 |
| `BalanceInquiryTest.test.js` | UR-3 · SR-3.3 |
| `DepositFundsTest.test.js` | UR-4 · SR-3.2, SR-3.4 |
| `WithdrawalAtomicTest.test.js` | UR-5 · SR-3.1, SR-3.4 |
| `SecurityBaselineTest.test.js`, `HealthCheckTest.test.js` | NFR security baseline, health endpoint |
| `PasswordResetTest.test.js` | Forgot / reset password (feature outside the SRS) |

```bash
cd src/server && npm install && npm test
```

`api_smoke_test.py` is an end-to-end check against a running stack: `python3 tests/api_smoke_test.py http://localhost:5000/api`.
