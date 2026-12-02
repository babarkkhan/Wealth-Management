# Maal Framework

**A calm, understandable starting point for a personal-finance app.**

Maal brings spending, account snapshots and transaction review into one responsive interface. This public starter shares the reusable product ideas and a small working implementation, using only fictional data.

It is a standalone developer demo, not a production financial service. It contains no personal records, bank connections, identity configuration, credentials or deployment infrastructure. All demo edits live in memory and disappear when the server restarts.

## Try it

Python 3.11+; Windows, Linux and macOS. No JavaScript build step or paid service.

```sh
git clone https://github.com/babarkkhan/maal-framework.git
cd maal-framework
python -m venv .venv
```

Windows PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Linux/macOS:

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Open **http://127.0.0.1:8767**. The server binds only to loopback. Use fictional data in this demo; a shared or hosted application needs its own persistence, access controls and operational design.

## Latest framework update

Editable account labels and types, consistent account hiding, separate investment activity, grouped allocation with inventory, remembered amount privacy, and quieter desktop/mobile layouts. See [changes](docs/CHANGELOG.md).

## Explore the experience

1. **Overview:** net worth, net spending, net cash flow and category breakdowns.
2. **Transactions:** search, assign a category inline, or select several transactions and categorize them together.
3. **Review:** classify repeated unresolved descriptions as one batch, separated by account and direction.
4. **Accounts:** edit names and compatible account types; hide quiet accounts across totals, activity and review without deleting their records.
5. **Import CSV:** select an account and drop several included sample files. Preview ready rows, invalid rows and possible duplicates before committing.
6. **Hide amounts:** conceal displayed amounts in the main interface and import preview; the preference is remembered in this browser.
7. **Asset allocation:** bank accounts / liquid, investment accounts / illiquid, and other assets, with expandable underlying records. Standalone fictional inventory is counted once; linked accounts are not duplicated.
8. **Investments:** a separate view for investment-account activity and security movements.

Start with `examples/activity.csv`; import it again to see duplicate detection. `examples/overlap.csv` demonstrates overlap within a multi-file batch. Imported rows remain unresolved until classified. The interface supports account editing, but has no account creation, persistent rules or live synchronization in this starter.

## Accounting conventions

- Amounts are integer cents internally; this starter reports in USD only.
- Expenses/outflows are negative; income and refunds are positive.
- Merchant refunds retain their expense category. Expense reimbursements reduce net spending.
- Own-account transfers, card payments and investment movements do not count as spending.
- Pending and unresolved activity is excluded from classified cash-flow totals. The review count stays visible.
- Account net worth uses separate signed account snapshots; asset allocation also includes standalone inventory. Importing activity does not update balances.
- Hidden accounts stay out of summaries, activity and review. They remain accessible in Accounts with Show hidden accounts.
- Liquid/illiquid labels are configurable presentation groups, not a determination of how readily individual securities can be sold.
- Duplicate checks flag an exact normalized combination of account, date, description and amount. They can exclude legitimate identical purchases and miss differently described duplicates. This is an extension point, not universal reconciliation.

## Build on it

| Module | Responsibility |
|---|---|
| `maal/ledger.py` | Amount validation, classification, totals and CSV previews |
| `maal/categories.py` | Editable groups, leaf categories and icons |
| `maal/sample.py` | Entirely fictional starting records |
| `maal/app.py` | Small Flask API, in-memory state and revision guards |
| `maal/static/` | Responsive HTML, CSS and JavaScript |
| `tests/` | Accounting, atomic updates, imports and request-boundary checks |

See [architecture](docs/ARCHITECTURE.md), [extension roadmap](docs/ROADMAP.md) and [contribution guidance](CONTRIBUTING.md). The core direction is explainable classification, review before uncertain imports, clear distinction between spending and money movement, and easy desktop/mobile use.

## Tests

```sh
python -m unittest discover -s tests -v
node --check maal/static/app.js
node tests/ui.cjs
```

Use the virtual environment's Python executable if it is not activated. Node is optional for development checks and is not needed to run the app. CI runs the Python suite on Windows and Linux.

## Scope and license

This repository has independent history and includes only the public starter. It does not include private application history, operational notes, statement samples or bank-specific adapters. No upstream build-guide text or third-party design assets are distributed. Icons are Unicode glyphs; fonts are system fonts; there are no external analytics or frontend CDN requests.

MIT licensed. Fork it, adapt the catalog, replace the in-memory store and build your own integrations.
