# System Block Diagram – Secure Web-Based Banking System

## 1. Overview

This document describes the system architecture of the Secure Web-Based Banking System. The architecture uses a private cloud network (VPC) divided into three main zones: Public Zone, Application Zone, and Data Zone.

The system follows a Modular Monolith architecture with two stateless application instances to support availability and reliability.

## 2. Architecture Components

### 2.1 Public Zone
- **Customer Web Browser:** Provides the user interface using HTML forms and JavaScript.
- **Internet:** Connects customers to the banking system.
- **API Gateway:** Handles incoming requests using TLS 1.3, Web Application Firewall (WAF), and rate limiting.
- **Load Balancer:** Distributes validated traffic between healthy application instances. Health checks run every 30 seconds, with failover routing.

### 2.2 Application Zone

The application zone contains two identical, stateless Banking Application instances.

Each instance contains four modules:

- **Authentication:** Handles user login, multi-factor authentication (MFA), and sessions.
- **Accounts:** Manages accounts, account rules, and interest.
- **Transactions:** Handles deposits, withdrawals, and account balances.
- **Audit:** Maintains immutable audit records.

Both instances provide the same functionality to improve availability and support failover.

### 2.3 Data Zone

The data zone contains:

- **Primary SQL Database:** Stores banking data and supports ACID transactions. Data is encrypted using AES-256 at rest.
- **Standby SQL Replica:** Maintains database replication and supports automatic failover.

The system uses one SQL database with separate logical schemas for Authentication, Accounts, Transactions, and Audit.

## 3. Notification Architecture

The Message Broker handles notification events only and is not used for money movement.

- Notification events are processed asynchronously.
- Balances and ledger updates remain synchronous within SQL transactions.
- The Email/SMS Service is an external notification provider.

Both application instances can publish notification events to the Message Broker.

## 4. Network Security

- The API Gateway is the only internet-facing application entry point.
- Application and database components remain inside the private VPC.
- HTTPS traffic uses TLS 1.3.
- Database information is encrypted at rest using AES-256.
- The Load Balancer routes traffic only to healthy application instances.

## 5. High Availability and Reliability

The architecture improves availability through:

- Two identical stateless application instances.
- Load balancing and health checks every 30 seconds.
- Failover routing to a healthy application instance.
- Primary and standby SQL database replication.
- Separation of notification processing from financial transactions.

## 6. Architecture Diagram

The editable diagrams.net source file and exported PNG are provided alongside this document:

- `02-system-block-diagram.drawio`
- `02-system-block-diagram.png`
