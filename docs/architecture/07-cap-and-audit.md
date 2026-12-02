# 7. CAP Theorem Analysis & Immutable Audit Logs

This document builds on the architecture selected in `01-pattern-rationale.md`: a Modular Monolith with several identical application instances behind a load balancer, one SQL database with a standby replica, and an Audit module that writes inside the same transaction as the balance change.

## 7.1 The CAP theorem

A distributed system can fail in many ways. One of them is a network partition (P): the network between parts of the system breaks, so they cannot talk to each other. When that happens, the system must choose between two things:

- **Consistency (C):** everyone always sees the correct, latest data.
- **Availability (A):** the system always answers, even if the data might be old.

The system cannot have both during a partition. It must give up one of them.

## 7.2 Our consistency choices

| Part of the system | Choice | Why |
|---|---|---|
| Balances, deposits, withdrawals | CP (consistency first) | A wrong balance could let a customer withdraw money they do not have. It is better to refuse for a moment than to be wrong. |
| Notifications (e-mail/SMS, sent through a message broker) | AP (availability first) | A late email is acceptable. It is sent when the network comes back. |

## 7.3 Network partition scenarios

| Failure | What the system does |
|---|---|
| An application copy cannot reach the database | That copy refuses money operations with "try again later". The load balancer sends customers to a healthy copy. |
| The main database fails | The standby replica takes over. Operations pause for a short moment and no data is lost. |
| Main and standby database lose contact with each other | Only one of them is allowed to accept writes, so two different balances can never exist. This prevents "split-brain". |
| The message broker is unreachable | Money operations still work. Notifications wait and are sent later. |

## 7.4 Immutable audit log design

**What is recorded:** logins, failed logins, account lockouts, account creation, deposits, withdrawals and role changes.

**What each entry contains:** time, user ID, action, account ID, amount (if any), IP address and result (success or failed).

**Immutable:** the audit table only allows adding new rows. Nobody can change or delete a row, not even an administrator.

**Same transaction:** for money operations, the audit entry is written in the same database transaction as the balance change. This means there is never a money change without a record.

**Who can read it:** only the Auditor role.

**How long it is kept:** at least 7 years.

**Extra protection:** each entry stores a hash of the previous entry. If anyone tampers with an old entry, the chain breaks and the change is detected.
