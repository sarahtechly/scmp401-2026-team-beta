# 1. Architectural Pattern Selection & Trade-Off Rationale

**Project:** Secure Web-Based Banking System · **Team:** Team Beta · **Milestone:** 2 – System Architecture
**Author:** Sara (Product Owner)

## 1.1 Purpose

This document records which architectural pattern Team Beta selected for the Secure Web-Based Banking System, how all twelve patterns from Chapter 5.2 were evaluated, and why the selected pattern best satisfies the non-functional requirements (NFRs) defined in the Milestone 1 SRS (`docs/SRS.md`, Section 5).

## 1.2 Architectural Drivers

Chapter 5.1 states that architecture has a fundamental influence on a system's non-functional properties (Table 4.2). The drivers below come from the Milestone 1 SRS and are mapped to those quality attributes.

| Quality attribute (Ch. 5.1, Table 4.2) | Requirement from the SRS | What it demands from the architecture |
|---|---|---|
| Reliability | Deposits and withdrawals are atomic; the balance never goes below its floor; every change has a ledger record (SR-3.1, SR-3.2, SR-3.4) | Balance update and ledger write must commit or roll back together, in one ACID transaction |
| Security | TLS 1.3 in transit, AES-256 at rest, BCrypt (cost 12) passwords, MFA, account lockout (SR-1.1 – SR-1.4) | Protection at every layer, so one breached component does not expose the whole system |
| Responsiveness | Balance inquiry < 1.5 s under 50 concurrent requests | Few network hops per request; no chains of remote calls |
| Availability | ≥ 99.9% uptime (≈ 43 minutes downtime per month) | Redundant components, failure detection and automatic switch-over |
| Resilience | Every monetary transaction appends an immutable audit entry | Operations remain recorded and recoverable after a partial failure |
| Maintainability | All code passes automated JUnit tests before merge | Clear module boundaries and a business core that can be tested in isolation |

## 1.3 Evaluation of the Twelve Patterns

All twelve patterns from Chapter 5.2 were evaluated, grouped by the four categories of the pattern taxonomy. *Fit* is how well the pattern meets the drivers above.

### Category 1 – Monolithic Foundations

| # | Pattern | Primary problem solved | Fit for our system | Decision |
|---|---|---|---|---|
| 1 | Monolith (2-Tier / MVC) | Initial velocity and simple deployment | High for transactions and speed (zero network latency between components), but tight coupling makes the code hard to maintain as it grows | Not selected alone; its MVC separation is used inside each module |
| 2 | Modular Monolith | Code domain coupling in monoliths | High: single deployment keeps transactions atomic, while bounded contexts and public module APIs keep the code separated | **Selected as primary pattern** |

### Category 2 – Distributed Systems

| # | Pattern | Primary problem solved | Fit for our system | Decision |
|---|---|---|---|---|
| 3 | Microservices | Team scale and independent deployments | Low: database-per-service turns a withdrawal into a distributed transaction (Saga pattern) with eventual consistency and high DevOps load | Rejected |
| 4 | Backends for Frontends (BFF) | Over/under-fetching on diverse clients | Low: the system has one web client, so dedicated per-client backends add a layer without benefit | Rejected; reconsidered if a mobile app is added |
| 5 | Micro Frontends | Monolithic frontend release bottlenecks | Low: built for large enterprises with many autonomous UI teams; our single web interface is small | Rejected |

### Category 3 – Decoupled & Domain-Driven

| # | Pattern | Primary problem solved | Fit for our system | Decision |
|---|---|---|---|---|
| 6 | Event-Driven (EDA) | Synchronous service coupling and latency | Strong for auditability and financial ledgers, but eventual consistency is unsafe for changing balances | Rejected for money movement; considered for notifications later |
| 7 | Hexagonal (Ports & Adapters) | Infrastructure lock-in and testability | High: isolating the business rules behind ports makes them testable with mock adapters | **Adopted** for the data access boundary of each module |
| 8 | Clean / Onion | Framework dependency and tight coupling | High, with the same benefit as Hexagonal (inward dependency rule) but more boilerplate | Not adopted separately; Hexagonal already gives this benefit |
| 9 | CQRS | Read vs write throughput imbalance | Low: the read index lags behind the write database, so a customer could see an outdated balance | Rejected |

### Category 4 – Emerging & AI Kernels

| # | Pattern | Primary problem solved | Fit for our system | Decision |
|---|---|---|---|---|
| 10 | Zero Token Architecture | Personal data leaking to external LLM services | Not applicable: the system does not send any data to external AI or LLM services | Not applicable |
| 11 | AI Agent Architecture | Multi-step autonomous tasks | Not applicable: no autonomous agents in scope; non-deterministic execution is also unsuitable for money movement | Not applicable |
| 12 | Microkernel (Plugin) | Core engine extensibility without rebuilds | Low: the system has no requirement for third-party plug-ins | Rejected |

### 1.3.1 Why the closest alternatives were rejected

- **Microservices.** A withdrawal changes the account balance and writes a ledger record. With a database per service, these would live in separate databases, and keeping them consistent needs the Saga pattern with compensating actions and eventual consistency. That makes the SRS guarantees "the balance never goes below its floor" and "no change without a ledger record" much harder to keep, and the extra network calls work against the 1.5 s target. Chapter 5.1 gives the same guidance: when structured data is updated by different features, *"it is usually best to have a single shared database that provides locking and transaction management. If data is distributed across services, you need a way to keep it consistent and this adds overhead."*
- **Event-Driven.** Chapter 5.2 lists financial ledgers as an ideal use, because events form a durable, auditable history. The problem is that consumers process events later (eventual consistency). For a balance, this means the account could briefly show money that has already been withdrawn, so a second withdrawal could overdraw it. The balance check and update must therefore be synchronous. Event-driven messaging remains a good option for side effects that can safely happen later, such as e-mail or SMS notifications.
- **CQRS.** Separate read and write stores give fast queries, but the read side lags behind the write side. A balance inquiry (UR-3) must always show the current balance.

## 1.4 Selected Architecture: Modular Monolith with Layered, Hexagonal Modules

The system is built as **one deployable application** (Pattern 2) divided into **bounded-context modules**. Inside each module, code is organised in **layers**, and the database is reached through **ports and adapters** (Pattern 7). The application sits behind an **API gateway** and runs as several identical, stateless instances behind a load balancer, which follows the multi-tier client-server architecture described in Chapter 5.1.

**Modules (bounded contexts)**

| Module | Responsibility | SRS link |
|---|---|---|
| Authentication | Login, BCrypt verification, MFA, lockout, sessions | UR-1, SR-1.x |
| Accounts | Account creation, Current/Savings rules, interest | UR-2, SR-2.x |
| Transactions | Deposits, withdrawals, balance inquiry, ledger | UR-3 – UR-5, SR-3.x |
| Audit | Immutable audit log of security and monetary events | SR-3.4, NFR Audit trail |

**Rules between modules** (from the Modular Monolith pattern)

- Modules communicate **only through public module APIs**, never by calling each other's internal classes.
- Each module has its **own database schema**; no module queries another module's tables.
- All schemas live in **one relational (SQL) database**. Chapter 5.1 notes that relational databases are *"particularly suitable for situations where you need transaction management"*. Because the schemas share one database, a withdrawal can update the balance (Transactions) and write the audit entry (Audit), each through its own module API, inside a **single ACID transaction**.

**Layers inside the system, mapped to Chapter 5.1 (Figure 4.10)**

| Generic web layer (Ch. 5.1, Table 4.6) | Our implementation |
|---|---|
| Browser-based user interface | Web client: HTML forms and JavaScript input validation |
| Authentication and UI management | API gateway (TLS, WAF, rate limiting) and the Authentication module |
| Application-specific functionality | Application services in each module, for example "withdraw funds", which control the database transaction |
| Basic shared services | Domain rules (overdraft L_max = USD 500.00, minimum balance B_min = USD 100.00, interest) and the Audit module |
| Database and transaction management | Relational database with transaction management, row locking, AES-256 storage encryption, and a standby replica |

Following Chapter 5.1, each layer interacts only with the layer directly below it.

## 1.5 Security in Layers

Chapter 5.1 (Table 4.5) warns that *"if there is only a single security component in a system, this represents a critical system vulnerability"*, and that distributing security across layers makes the system more resilient (the Rogue One example). The architecture therefore applies protection at every layer, so an attacker who passes one layer still faces the next:

| Layer | Protection |
|---|---|
| Network edge | TLS 1.3 only; Web Application Firewall (WAF) and rate limiting at the API gateway |
| Authentication | BCrypt (cost 12) password check, MFA code, lockout after 3 failures in 5 minutes |
| Session | Signed JWT issued after MFA, stored in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie so browser scripts cannot read it; expires after 30 minutes |
| Application | Role-based access control: every module checks the caller's role and that the account belongs to the caller |
| Data | AES-256 encryption at rest; the audit table accepts inserts only, never updates or deletes |

The full security specification is in `05-security.md`.

Chapter 5.1 also notes the trade-off between security and usability: too many layers frustrate users. MFA is therefore required at login, but the 30-minute session means customers do not re-authenticate for every operation.

## 1.6 How the Selected Architecture Satisfies the NFRs

| NFR from the SRS | Target | How the architecture meets it |
|---|---|---|
| Transaction atomicity | 0 balances below floor; 0 changes without a ledger record | The Transactions module updates the balance and writes the ledger record inside one database transaction; any error rolls back both. The account row is locked during the transaction, so concurrent withdrawals cannot overdraw it. |
| Encryption in transit | TLS 1.3 | TLS terminates at the API gateway; traffic inside the private network is also encrypted. Older TLS versions and plain HTTP are refused. |
| Encryption at rest | AES-256 | The database uses AES-256 storage encryption; no module stores data outside it. |
| Authentication | BCrypt cost 12, MFA, lockout | Handled by the Authentication module, with additional checks at the gateway and in every module (Section 1.5). |
| Response time | < 1.5 s with 50 concurrent requests | A balance inquiry is one in-process call and one indexed database read, with no remote service hops. |
| Availability | ≥ 99.9% | Chapter 5.1 states that availability comes from redundant components, *sensor* components that detect failure and *switching* components that move work to a redundant component. Here: at least two identical application instances (redundancy), health checks every 30 seconds (sensor), and a load balancer that stops sending traffic to a failed instance (switching). The database has a standby replica with automatic failover. |
| Audit trail | Immutable entry per monetary transaction | The Audit module is called by every operation within the same transaction; its table allows inserts only. |
| CI / testing | JUnit tests pass before merge | Because of the Hexagonal ports, business rules have no infrastructure dependencies and are tested with fast unit tests and mock adapters in the CI pipeline. |

## 1.7 Trade-Offs and Risks

Chapter 5.1 notes that some quality attributes oppose each other, so only the most important can be optimised. The trade-offs accepted are:

| Trade-off (Ch. 5.1) | Our decision | Mitigation |
|---|---|---|
| Maintainability vs performance | Modules run in one process instead of as separate services, favouring performance and transaction integrity over independent deployment | Strict module boundaries keep the code maintainable |
| Security vs usability | Security in several layers, but not more than necessary | One MFA step per session; 30-minute session |
| Availability vs time-to-market | Redundant instances and a database replica add cost and setup time | Stateless instances and containers keep redundancy simple to operate |

| Risk | Impact | Mitigation |
|---|---|---|
| The whole application is deployed together | A change in one module requires redeploying everything | Automated CI/CD pipeline; rolling deployment across instances so there is no downtime |
| Scaling is per application, not per module | If only transactions are busy, the whole application must be scaled | Instances are stateless, so adding more is simple; acceptable at the expected load |
| Illegal cross-module calls (the main weakness of the Modular Monolith in Chapter 5.2) | Modules become tangled and lose their boundaries | Public module APIs only, separate schemas, and checks in every pull request review |
| One shared database | Potential single point of failure | Standby replica with automatic failover; regular backups |

## 1.8 Future Evolution

Because each module already has a clear boundary and its own schema, a module can later be extracted into a separate service if it needs to scale independently. If a mobile app is added, a Backends for Frontends layer can be introduced in front of the application. Notifications are the natural first use of event-driven messaging.

## 1.9 Summary

Team Beta selected a **Modular Monolith** (Pattern 2), with **layered** modules that reach the database through **Hexagonal ports** (Pattern 7), deployed behind an API gateway with redundant instances. It was chosen because it keeps every money movement inside a single ACID transaction on a relational database, applies security in several layers, avoids network hops that would slow responses, and is realistic for a seven-person team to build and test. Microservices, Event-Driven and CQRS were rejected for money movement because their distributed data and eventual consistency conflict with the SRS requirement that balances are always correct; Zero Token and AI Agent architectures do not apply because the system uses no external AI services.
