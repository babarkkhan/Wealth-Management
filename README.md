# Wealth Management - Maal

Maal is an open-source personal finance framework for tracking spending, reconciling investment balances and exploring net worth over time. Built with Python, Flask and JavaScript, it runs locally in a browser with no external services.

[Try it](#try-it) · [Design decisions](docs/ARCHITECTURE.md) · [Changelog](docs/CHANGELOG.md) · [Roadmap](docs/ROADMAP.md)

## The problem

A credit card payment can look like a second expense. Two exports can include the same purchase. An overnight portfolio estimate can disagree with a closing statement. Maal separates activity from valuation and keeps the evidence behind each balance so you can explain how the numbers changed.

## Screenshots

These illustrations use temporary examples with all amounts hidden. A fresh workspace starts empty.

![Net worth over two years with a chart, table and date controls](docs/screenshots/overview.jpg)

<details>
<summary>Review purchases on desktop and mobile</summary>

![Search transactions and assign a category to several at once](docs/screenshots/activity.jpg)

<img src="docs/screenshots/mobile.jpg" width="280" alt="Group repeated purchases by description on a phone">

</details>

## What works today

| Workflow | How Maal handles it |
| --- | --- |
| Import activity | Drop multiple CSV files, preview invalid rows and exclude likely duplicates before committing. |
| Review spending | Classify purchases inline or in batches. Group repeated descriptions by account and direction. Separate reimbursements, transfers and investments from ordinary spending. |
| Track wealth | Record dated balances, group assets and switch between a chart and a table for periods up to two years. Hide an account across summaries and review. |
| Reconcile sources | Retain competing observations, choose a value by source and surface material differences. For the same date, account value history takes precedence over statements, followed by feed estimates and performance values. |
| Work across devices | Use the responsive interface with keyboard controls, phone navigation and remembered amount visibility. |

## Try it

Python 3.11 or newer and Git are enough to run the app. The interface has no front-end build step.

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

Open [the local workspace](http://127.0.0.1:8767). Use example values only. The single-process server keeps records in memory and clears them on restart. It has no authentication, durable storage, live bank connection or trading access.

### A five-minute walkthrough

1. Choose **Add account**. Enter a checking account name, a date and an example statement balance.
2. In **Accounts**, record a feed estimate for the same date that differs by more than 1% and 100 USD. **Overview** keeps the statement balance and shows the difference. Add another date to see the trend.
3. Choose **Import CSV** and try [activity.csv](examples/activity.csv) together with [overlap.csv](examples/overlap.csv). Inspect the duplicate preview before saving.
4. Open **Review** to assign categories. Compare spending with net worth. Importing purchases changes activity totals while the dated balances remain independent.

## Build on Maal

- **A budgeting tool** can use the [ledger](maal/ledger.py) and [category catalog](maal/categories.py) to calculate monthly totals and set spending targets.
- **A portfolio tracker** can supply dated observations to the [valuation engine](maal/valuations.py). A data adapter can specify the comparable closing date for an overnight update.
- **An investment planning tool** can supply holdings to the [lot calculator](maal/static/history.js) to compare hypothetical proceeds and gains by purchase date. The starter has no preloaded portfolio or tax engine.

Before handling real records, design access controls, encrypted persistence, backups and recovery for your environment. See [architecture and limits](docs/ARCHITECTURE.md) and [security](SECURITY.md).

## Development

With the virtual environment active, run the Python suite and JavaScript checks. Node is only needed for development checks.

```sh
python -m unittest discover -s tests -v
node --check maal/static/history.js
node --check maal/static/app.js
node tests/ui.cjs
```

[CI](https://github.com/babarkkhan/Wealth-Management-Maal/actions) runs on Windows and Linux. Contributions are welcome under the [MIT license](LICENSE). See [contribution guidance](CONTRIBUTING.md).
