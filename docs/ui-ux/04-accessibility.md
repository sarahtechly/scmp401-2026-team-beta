# 4. Accessibility (WCAG 2.1 AA)

This table lists the accessibility rules (WCAG 2.1 level AA) that our screens follow, and what we did for each one.

| WCAG rule | What we did |
|---|---|
| 1.4.3 Contrast | Text #1F2937 on white (14.7:1), primary blue #1E40AF (8.7:1), error red #B91C1C (6.5:1). All are above the 4.5:1 minimum. |
| 1.4.1 Use of colour | Errors also have an icon and text, not colour only. Negative balances show a "−" sign. |
| 2.1.1 Keyboard | Everything works with Tab, Enter and Esc. Modals close with Esc. |
| 2.4.7 Focus visible | A 3 px orange focus outline on every control. |
| 2.4.1 Skip link | A "Skip to main content" link at the top of the page. |
| 3.3.1 / 3.3.3 Errors | The error says which field is wrong and how to fix it. |
| 4.1.3 Status messages | Banners use `role="alert"`. Balance updates use `aria-live="polite"`. |
| 2.5.5 Target size | Buttons are at least 44 × 44 px. |
| 1.3.1 Labels | Every input has a `<label for>`. Tables use `<th scope>`. |
| 2.2.1 Timing | The session timer is visible. A 30-minute session is required for security (SR-1.4). |
