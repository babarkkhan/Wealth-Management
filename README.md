# Wealth Management - Maal

Maal is a self-hosted personal finance app for tracking spending, net worth and investments in one place. Start with an empty ledger, connect a bank through **SimpleFIN Bridge**, or import your own files. The app runs on your computer with one owner login and encrypted storage. No hosted Maal account is required.

[Connect a bank](docs/SIMPLEFIN.md) · [Backups and hosting](docs/SETUP.md) · [Investment imports](docs/INVESTMENTS.md) · [Changelog](docs/CHANGELOG.md)

![Transaction list with fictional merchants and amounts hidden](docs/screenshots/activity.jpg)

## Run locally

Use Git and Python 3.13. Open a terminal in a folder where you keep code. **Already cloned the earlier demo?** Skip to [Upgrading](#upgrading).

```sh
git clone https://github.com/babarkkhan/Wealth-Management-Maal.git
cd Wealth-Management-Maal
```

**Windows PowerShell**

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

**macOS or Linux**

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run.py
```

1. Choose a password of 12–256 characters in the terminal. Your typing stays hidden. Keep the terminal running.
2. Open [http://127.0.0.1:8767](http://127.0.0.1:8767) on that computer and sign in. Use that exact address.
3. Open **Accounts → Connections → Paste Setup Token** for [SimpleFIN](docs/SIMPLEFIN.md). The bank feed needs your own SimpleFIN Bridge account and may cost money. You can use Maal without it.
4. For a manual start, add an account under **Accounts**, then use **Import files**. Try [a tiny fictional CSV](examples/activity.csv) in a test workspace. Choose its date range in Transactions. Review the preview before saving.
5. Use **Transactions → By merchant** to classify a whole group. Check **Needs review** and **Transfers & duplicates** before relying on reports.

Press Ctrl+C to stop. Repeat just the `run.py` command to restart. Bank sync runs while the server is on, even with the browser closed. Your data lives in `~/.maal` outside the project. [Back it up](docs/SETUP.md#backups) before using real records.

## Upgrading

Stop the old process, back up any saved workspace, then run `git pull --ff-only origin main` in your existing clone on `main`. Run the installation commands for your OS above, skipping the first line if you already have a working virtual environment. Reload the browser after restarting. The old in-memory demo had no persistent ledger to migrate.

## What you can do

- **Track accounts.** Link bank feeds, set account types and owners, hide an account from totals while keeping it synced, and check for missing history.
- **Reconcile records.** Combine posted activity with CSV, Excel and supported text PDF statements. Review duplicate candidates, transfers and refunds. Build recurring category rules.
- **Estimate federal tax.** [Tax planning](docs/TAX_PLANNING.md) covers a 2026 joint scenario, IRA contributions, foreign exclusions and assumption review.
- **Plan.** Explore historical net worth, cash flow, asset allocation, monthly budgets and zakat estimates. Household, Primary and Partner are reporting views under one login.
- **Review investments.** Import holdings and lots, compare sale scenarios and optionally request IEX quotes with Alpaca paper credentials. Maal has no trading or payment controls.
- **Use your own services.** Optional AI review uses your own OpenAI project key. Read the data-sharing details before connecting. The default local installation needs no third-party credentials.

![Overview with illustrative accounts and amounts hidden](docs/screenshots/overview.jpg)

Screenshots use a disposable workspace. Nothing is preloaded. Reporting is USD-first. Institution coverage, feed history and statement formats vary. Verify reports and estimates against your original records. For access from a phone, use the [authenticated HTTPS setup](docs/SETUP.md#remote-access).

[Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
