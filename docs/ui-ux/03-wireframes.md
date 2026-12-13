# 3. Wireframes & Screen Layout Specifications

Tool: draw.io (source: `wireframes/wireframes.drawio`). One frame per screen, 1280 px wide (desktop).

**Layout grid:** 12 columns, 1120 px content container, 24 px gutters, 8 px spacing scale. On mobile (below 768 px) the layout is 1 column; the two account cards are 6 + 6 columns on desktop and 12 on mobile.

**Shared rules for every screen**

| Rule | Specification |
|---|---|
| Error banner | Red box at the top of the form, `role="alert"`, shows the error code (for example `ERR_INVALID_MFA`) plus a plain sentence. An icon and text are used, not colour only. |
| Confirmation modal | Used for freezing an account and for using the overdraft. Uses `<dialog>`; keyboard focus starts on **Cancel** (the safe choice); Esc closes it. |
| Accessibility | A label on every field, 3 px visible focus outline, buttons at least 44 × 44 px, text contrast at least 4.5:1. See `04-accessibility.md`. |
| Numbers | Current overdraft limit $500.00 (floor −$500.00); Savings minimum $100.00; Savings interest 2.5% a year. |

## 3.1 Sign in

![Sign in](wireframes/01-sign-in.png)

**Component hierarchy:** Page → Main (`view-login`) → Card → Heading, Error banner, Form (`login-form`: 2 fields, button), Link

| # | Element | Note |
|---|---|---|
| 1 | Error banner | Red box at the top of the form with `role="alert"`. Shows the code (`ERR_INVALID_CREDENTIALS` or `ERR_ACCOUNT_LOCKED`) plus a plain sentence. Hidden until an error happens. |
| 2 | User ID field | Visible label above it (`<label for>`). Input id `login-username`. |
| 3 | Password field | Visible label above it. Input id `login-password`, characters hidden. |
| 4 | Continue button | Submits the form. At least 44 × 44 px; visible 3 px focus outline. |
| 5 | Create your login link | Opens the Register screen. |

## 3.2 MFA code

![MFA code](wireframes/02-mfa.png)

**Component hierarchy:** Page → Main (`view-mfa`) → Card → Heading, Help text, Error banner, Form (`mfa-form`: code field, button), Link

| # | Element | Note |
|---|---|---|
| 1 | Error banner | Shows `ERR_INVALID_MFA` and a sentence that says how to fix it (use the newest code). `role="alert"`. |
| 2 | 6-digit field | Numeric keyboard on phones (`inputmode="numeric"`), one-time-code autofill, label above. |
| 3 | Verify button | Submits the code. 44 × 44 px minimum. |
| 4 | Back link | Returns to Sign in. |

## 3.3 Register

![Register](wireframes/03-register.png)

**Component hierarchy:** Page → Main (`view-register`) → Card → Heading, Error banner, Form (`register-form`: 2 columns of fields, password rules, button)

| # | Element | Note |
|---|---|---|
| 1 | Error banner | `ERR_VALIDATION` or `ERR_DUPLICATE` with a plain sentence. `role="alert"`. |
| 2 | Personal details | Full name, User ID, email, phone. Every field has a visible label. |
| 3 | Password field | Id `reg-password`. Rules below it update live. |
| 4 | Confirm field | Id `reg-confirm`. Must match the password. |
| 5 | Live password rules | Each rule changes from ○ to ✔ when met (a symbol and text, not colour only). Announced with `aria-live="polite"`. |
| 6 | Create login button | Starts registration, then goes to MFA setup. |

## 3.4 MFA setup

![MFA setup](wireframes/04-mfa-setup.png)

**Component hierarchy:** Page → Main (`view-enroll`) → Card → Heading, Error banner, Step 1 (setup key + Copy), Step 2 (form `enroll-form`)

| # | Element | Note |
|---|---|---|
| 1 | Error banner | Shows `ERR_INVALID_MFA` if the first code is wrong. |
| 2 | Setup key + Copy | Text the user can copy (id `enroll-secret`). A QR code is not needed for the prototype. |
| 3 | 6-digit code field | Id `enroll-code`, labelled by the Step 2 text. |
| 4 | Verify and finish | Confirms the app works, then signs the user in. |

## 3.5 Dashboard

![Dashboard](wireframes/05-dashboard.png)

**Component hierarchy:** Page → Top bar (`main-nav`, `user-name`, `session-timer`, `sign-out`) → Main (`view-dashboard`) → Account cards (`account-cards`) → Card (title, number, balance, details) → Quick actions → Recent activity (`recent-feed`)

| # | Element | Note |
|---|---|---|
| 1 | Top bar | Menu, user name, session timer, Sign out. Same on every signed-in screen. |
| 2 | Session timer | Shows the 30-minute session countdown (visible, WCAG 2.2.1). Updates with `aria-live="polite"`. |
| 3 | Current account card | 6 of 12 columns on desktop, 12 on mobile. Shows balance, overdraft limit $500, available amount. |
| 4 | Overdraft-in-use bar | Bar plus the text “$0.00 of $500.00”, so it does not depend on colour. |
| 5 | Savings account card | Other 6 columns. Shows balance, minimum $100, interest 2.5%. |
| 6 | Recent activity | List id `recent-feed`. Negative amounts show a “−” sign. |

## 3.6 Transfer form

![Transfer form](wireframes/06-transfer.png)

**Component hierarchy:** Page → Top bar → Main (`view-transfer`) → Card → Heading, Error banner, Form (`transfer-form`: From, To mode, Target, Amount + hint, Reference, Review)

| # | Element | Note |
|---|---|---|
| 1 | Error banner | Shows `ERR_INVALID_AMOUNT`, `ERR_SAME_ACCOUNT`, `ERR_NOT_FOUND` or `ERR_ACCOUNT_INACTIVE`. |
| 2 | From (select) | The customer's own accounts, with the balance shown. |
| 3 | To: own or other | Radio buttons `tr-mode`: own account, or another customer of our bank by 10-digit number. Other banks are out of scope. |
| 4 | Target field | Select for own account, or the 10-digit input for another customer. |
| 5 | Amount + hint | “Available: $…” is under the field (id `tr-available`) so the customer sees the limit before typing. |
| 6 | Reference | Optional text, id `tr-desc`. |
| 7 | Review button | Checks the amount. If it uses the overdraft, opens the overdraft warning (screen 7). |

## 3.7 Overdraft warning modal

![Overdraft warning modal](wireframes/07-overdraft-warning.png)

**Component hierarchy:** Page (dimmed) → `modal-confirm` (`<dialog>`) → Title (`mc-title`), Body (`mc-body`), Summary, Buttons (`mc-cancel`, `mc-ok`)

| # | Element | Note |
|---|---|---|
| 1 | Title | Warning symbol plus the question, not colour only. |
| 2 | Summary | From, amount, balance now, overdraft limit. |
| 3 | Balance after | Shown with a “−” sign (here −$400.00). |
| 4 | Cancel button | Thick outline = keyboard focus starts here (id `mc-cancel`). Esc closes the dialog. |
| 5 | Confirm button | Id `mc-ok`. Only this uses the overdraft. |

## 3.8 Error modal

![Error modal](wireframes/08-error-insufficient-funds.png)

**Component hierarchy:** Page (dimmed) → `modal-error` (`<dialog>`) → Heading (`me-heading`), Code (`me-code`), Body (`me-body`), Button (`me-ok`)

| # | Element | Note |
|---|---|---|
| 1 | Heading | Symbol plus words. The dialog has `role="alertdialog"`. |
| 2 | Error code | Shows `ERR_INSUFFICIENT_FUNDS` (HTTP 409). |
| 3 | Available amount | From the server's `details.available`. |
| 4 | The rule | Explains the −$500 floor and tells the user how to fix it (WCAG 3.3.3). |
| 5 | OK button | Closes the dialog and returns to the amount field (id `me-ok`). |

## 3.9 Receipt

![Receipt](wireframes/09-receipt.png)

**Component hierarchy:** Page → Top bar → Main (`view-receipt`) → Card → Heading, Details (`receipt-details`), Buttons (`receipt-print`, back)

| # | Element | Note |
|---|---|---|
| 1 | Success heading | Announced with `aria-live="polite"`. Symbol plus words. |
| 2 | Receipt details | Container `receipt-details`: transaction ID, date, amount, from, to. |
| 3 | Balance after | Shows the new balance (can be negative, with “−”). |
| 4 | Print button | Id `receipt-print`. Print styles hide the top bar. |
| 5 | Back button | Returns to the dashboard. |

## 3.10 History

![History](wireframes/10-history.png)

**Component hierarchy:** Page → Top bar → Main (`view-history`) → Filters (`history-filters`) → Table (`history-rows`) → Pagination (`history-prev`, `history-next`)

| # | Element | Note |
|---|---|---|
| 1 | Filters | Account, type, status (ids `hf-account`, `hf-type`, `hf-status`). Each has a label. |
| 2 | Table header | `<th scope="col">` so screen readers know the columns. |
| 3 | Rows | Body id `history-rows`. A failed row shows the status in words. |
| 4 | Amount sign | Money out shows “−”, money in shows “+”, so colour is not the only signal. |
| 5 | Pagination | Buttons `history-prev` and `history-next` with “Page x of y”. |

## 3.11 Admin: customers

![Admin: customers](wireframes/11-admin-customers.png)

**Component hierarchy:** Page → Top bar → Main (`view-admin-customers`) → Search (`ac-search-form`) → List (`ac-list`) → Accounts table → Confirmation modal (`modal-confirm`)

| # | Element | Note |
|---|---|---|
| 1 | Search | Form `ac-search-form`, input `ac-search`. |
| 2 | Customer list | Container `ac-list`. The selected customer is highlighted and in bold. |
| 3 | Accounts table | Shows each account, status and balance. `<th scope="col">`. |
| 4 | Freeze button | A destructive action, so it always opens the confirmation popup. |
| 5 | Confirmation popup | Uses `modal-confirm`. Esc closes it. |
| 6 | Reason field | Required (id `mc-extra`). Stored in the audit log. |
| 7 | Cancel button | Focus starts on Cancel (the safe choice). |

## 3.12 Auditor: audit log

![Auditor: audit log](wireframes/12-audit-log.png)

**Component hierarchy:** Page → Top bar → Main (`view-audit`) → Filters (`audit-filters`) → Verify (`audit-verify`, `audit-verify-result`) → Table (`audit-rows`) → Pagination

| # | Element | Note |
|---|---|---|
| 1 | Filters | From/to date, transaction ID, event type, outcome (ids `af-from`, `af-to`, `af-tx`, `af-event`, `af-outcome`). |
| 2 | Verify integrity | Button `audit-verify` checks the hash chain. |
| 3 | Verify result | Text `audit-verify-result`, announced with `aria-live="polite"`. Also shows the broken entry id if the chain is invalid. |
| 4 | Table header | `<th scope="col">`. Body id `audit-rows`. |
| 5 | Read-only table | No edit or delete controls anywhere: the audit log is append-only and the Auditor is read-only. |
| 6 | Pagination | Previous / Next with page count. |
