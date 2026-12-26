# Wealth Management - Maal changelog

## 2026-12-25 - Historical balance sources

- Record account value history separately from performance figures that may include accrued income.
- Keep large differences visible even when the feed supplies the selected balance. Adapters can assign an overnight update to its valuation date without losing the original observation.

## 2026-12-25 · Balance reconciliation and a clean start

- Start with an empty workspace. Create an account and enter dated balances directly from the interface. The generated account history and holdings have been removed from startup. The screenshots illustrate a populated workspace.
- Record competing observations for the same account and date. Statements, closing values, position snapshots and feed estimates retain their own records. The dashboard selects one and flags large discrepancies.
- The history chart and table use dates shared by visible accounts. Change is measured against the previous comparable observation.
- The lot calculator is now an extension for applications that supply holdings. The starter has no preloaded positions.
- [Read the design decisions](ARCHITECTURE.md) and [try an example](../README.md#try-it).

## 2026-12-25 · Chart and lot examples

- Explore two years of fictional account balances in a chart or a daily table. Choose a range, inspect a date and compare the latest day with the whole period. The browser remembers your view.
- Compare two purchase lots in Investing. Change the share count to preview proceeds and a gain or loss at a fixed example price. The demo cannot trade or calculate tax.
- Hidden accounts drop out of both history and lot selection. Missing balances leave the history unavailable so gaps cannot appear as losses.
- See [desktop and phone previews](../README.md#screenshots) with amounts hidden. The repository now uses the name **Wealth Management - Maal**.

## Earlier in December 2026

- Edit account names and compatible types from Accounts.
- Hide accounts consistently across summaries, transaction lists and review.
- Show investment activity separately from everyday transactions.
- Group allocation into liquid bank accounts, investment accounts and other assets.
- Include standalone fictional asset inventory without duplicating linked accounts.
- Remember the amount-visibility preference and reduce repetitive interface text.
- Extend API and browser-script tests; run them on Windows and Linux in CI.

This release is a provider-neutral demonstration with fictional records. It does not include a production database, bank credentials or adapters, login/authentication implementations, deployment configuration, personal transaction rules, or any private application's Git history. CSV is the only implemented import format; PDF/Excel parsing, reconciliation, persistent rules and live sync remain extension work.
