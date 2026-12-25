# Wealth Management - Maal

Explore two years of net worth, review spending by merchant and compare investment lots in a small, runnable personal finance app.

[What's changed](docs/CHANGELOG.md) · [Run locally](#try-it) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md)

## Screenshots

All records are fictional. Amounts are hidden in every preview.

![Overview with a two-year net worth trend and a choice of chart or daily table](docs/screenshots/overview.jpg)

<details>
<summary>Desktop transaction list and mobile review</summary>

![Search and assign categories across multiple transactions](docs/screenshots/activity.jpg)

<img src="docs/screenshots/mobile.jpg" width="300" alt="Phone view of transactions grouped for review">

</details>

## Try it

Use Python 3.11 or newer on Windows, Linux or macOS. No JavaScript build step or paid service is needed. The demo runs in memory and resets when the server restarts.

```sh
git clone https://github.com/babarkkhan/Wealth-Management-Maal.git
cd Wealth-Management-Maal
python -m venv .venv
```

On Windows with PowerShell

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

On Linux or macOS

```sh
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

Open **http://127.0.0.1:8767**. The server binds only to loopback. Use fictional data in this demo. A shared or hosted application needs its own persistence, access controls and operational design.

## Explore the experience

1. In **Overview**, switch between Chart and Table. Choose a period from one month to two years, then drag across the chart or use the arrow keys to inspect a date.
2. In **Review**, assign both cafe purchases in one batch. Groups respect account and payment direction. Use **Activity** to search or edit individual purchases.
3. In **Investing**, choose a purchase date and change the share count. Compare the proceeds and gain or loss for the same quantity at a fixed fictional price. This example excludes fees and tax. It has no live pricing or trading connection.
4. In **Accounts**, edit a label or hide an account. Watch its effect on history, allocation and activity. Show hidden accounts to bring it back.
5. Use **Hide amounts** to mask currency amounts in the interface and import preview. The browser remembers this preference. Descriptions and relative chart shapes remain visible.
6. Drag the example files into **Import CSV** to preview valid rows, duplicates and errors before saving.

Start with `examples/activity.csv`; import it again to see duplicate detection. `examples/overlap.csv` demonstrates overlap within a multi-file batch. Imported rows remain unresolved until classified. The interface supports account editing, but has no account creation, persistent rules or live synchronization in this starter.

## Accounting conventions

- Amounts are integer cents internally. This starter reports in USD only.
- Expenses/outflows are negative. Income and refunds are positive.
- Merchant refunds retain their expense category. Expense reimbursements reduce net spending.
- Own-account transfers, card payments and investment movements do not count as spending.
- Pending and unresolved activity is excluded from classified cash-flow totals. The review count stays visible.
- Account net worth uses separate signed account snapshots. Asset allocation also includes standalone inventory. Importing activity does not update balances.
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
node --check maal/static/history.js
node --check maal/static/app.js
node tests/ui.cjs
```

Use the virtual environment's Python executable if it is not activated. Node is optional for development checks and is not needed to run the app. CI runs the Python suite on Windows and Linux.

## Scope and license

This repository has independent history and includes only the public starter. It does not include private application history, operational notes, statement samples or bank-specific adapters. No upstream build-guide text or third-party design assets are distributed. Icons are Unicode glyphs. The app uses system fonts. There are no external analytics or frontend CDN requests.

MIT licensed. Fork it, adapt the catalog, replace the in-memory store and build your own integrations.
