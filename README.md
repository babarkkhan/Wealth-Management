# Wealth Management

[Amazon receipts](docs/RECEIPTS.md) let you split a card charge across products and categories. Import downloaded emails or sync a dedicated Gmail label using read-only access. For a single owner, Google Personal mode avoids weekly testing renewals. Recheck earlier emails after parser upgrades.

Turn on [automatic matching](docs/RECEIPTS.md#automatic-matching) for new Amazon purchases and full refunds on one account. Maal can reconcile several shipments to one bank charge. Reports separates uncertain receipts from those waiting for the bank. You can also [approve a single receipt](docs/RECEIPTS.md#one-time-approval-api) while keeping other receipts in review.

Maal is a self-hosted household finance app. Bring bank activity, statements and investment records into one ledger. See where your money went, compare spending with your monthly budget and check how long your cash would cover essential bills after paying off your cards.

Run Maal on your computer with one owner login and encrypted storage. Start with an empty workspace and [try a small CSV](examples/activity.csv), or connect your own **SimpleFIN Bridge** account for read-only bank sync. Manual imports work without a subscription.

[Get started](#run-locally) · [Upgrade](#upgrading) · [Connect a bank](docs/SIMPLEFIN.md) · [Backups and hosting](docs/SETUP.md) · [Investment imports](docs/INVESTMENTS.md) · [Changelog](docs/CHANGELOG.md)

![Transaction list with fictional merchants and amounts hidden](docs/screenshots/activity.jpg)

Start on [Overview](docs/screenshots/overview.jpg) to compare net worth and cash flow, then open recent activity. On a phone, tap [Filters](docs/screenshots/transactions-mobile.jpg) next to search to narrow transactions by account or category. Select a [balance row](docs/screenshots/balances.jpg) for account details and activity.

## How Maal keeps spending accurate

A card purchase, a card payment and a second copy of the purchase in a statement can all appear in the same month. Maal keeps the original records separate from the decisions you make about them.

- **Count the purchase once.** Import previews and bank sync check for overlaps. You can keep legitimate repeats, even when the dates and amounts match.
- **Separate payments from spending.** Maal now recognizes [common automatic payment credits](docs/SIMPLEFIN.md#automatic-card-payments) on credit cards as transfers. Check the withdrawal from your bank under **Transactions → Transfers & duplicates**.
- **Trace a total.** In Reports, compare cash flow, income and net spending for the selected period. Select a spending group to see its categories. Open **Review & data quality** for receipt and balance checks or expand **Review tools** for statements and history. Preview Reports on [desktop](docs/screenshots/reports.jpg) or [mobile](docs/screenshots/reports-mobile.jpg) with amounts hidden.

The app uses Python, Flask and a browser interface. [Architecture](docs/ARCHITECTURE.md) explains the single-writer ledger and import flow. The [roadmap](docs/ROADMAP.md) lists ways to extend it.

## Run locally

Use Git and Python 3.13. Open a terminal in a folder where you keep code. **Already have a clone?** Skip to [Upgrading](#upgrading).

```sh
git clone https://github.com/babarkkhan/Wealth-Management.git
cd Wealth-Management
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

Stop Maal and [back up the workspace](docs/SETUP.md#backups). From your existing clone on `main`, run `git pull --ff-only origin main`. Repeat the installation and launch commands for your OS above, skipping virtual environment creation if you already have one. Reload the browser. Existing transactions keep their classifications. New card payment detection applies on import.

## What you can do

- **Track accounts.** Link bank feeds, set account types and owners, and hide an account from totals while keeping it synced.
- **Reconcile records.** Combine posted activity with CSV, Excel and supported text PDF statements. Review duplicate candidates, transfers and refunds. Build recurring category rules.
- **Track shared bills.** Use Home / Shared expense repayments when you repay someone for your share. Use Expense reimbursements for money you receive. Count each purchase once.
- **Estimate federal tax.** [Tax planning](docs/TAX_PLANNING.md) covers a 2026 joint scenario, IRA contributions, foreign exclusions and assumption review.
- **Plan.** Explore historical net worth, cash flow, asset allocation, monthly budgets and zakat estimates. Household, Primary and Partner are reporting views under one login.
- **Review investments.** Import holdings and lots, compare sale scenarios and optionally request IEX quotes with Alpaca paper credentials. Maal has no trading or payment controls.
- **Use your own services.** Optional AI review uses your own OpenAI project key. Read the data-sharing details before connecting. The default local installation needs no third-party credentials.

## Set a household budget

### Monthly spending limit

1. In **Monthly budget → Household**, pick a month and choose **Use simple budget** or **Edit plan**. Start with **Total Income** available to the household. Keep amounts already deducted from pay out of your savings target. The first save covers all twelve months and replaces earlier household targets for that year. Existing records and reporting categories stay intact.
2. Enter whole dollars in either **Monthly** or **Annual**. Hide a column if you prefer. Changing a group distributes its total in proportion to its current lines. Expand a group to edit individual amounts. **Education** starts with five equal shares. Type over a child’s label to rename it for the year. Adding or removing a child adjusts the split across the year and preserves each monthly total.
3. Apply edits to one month, through December or to the full year. Annual always means the full calendar year. Maal keeps months outside your selection fixed, then divides the rest over the selected months. Earlier months in that range get any remaining whole dollars. A single eligible recurring pay plan covering the year links automatically. You can still adjust one payday from Overview.
4. For optional setup, open [**Settings → Preferences → Budget settings → Manage**](docs/screenshots/budget-settings.jpg) for the year. You can name an allowance, select its account or expand **Opening balances & bill dates**. Enter a January balance, monthly funding day and next bill to see how much you could have by its due date. If you exclude these funds from emergency cash, keep them out of your manual reserve to avoid counting them twice. No funds are transferred.

**Spending** compares the six spending groups below with their monthly targets. Merchant refunds reduce the matching cost. Income, savings (including Vacation and Charity), business costs and general reimbursements stay separate. If a group is over its limit, choose **Over budget** to see just the groups that need attention. A group can be within budget even when one of its subcategories is over.

Tap anywhere on a group to see posted transactions and exact totals. Expand **Subcategories** and select a line to filter the list. Select **Total** to see the whole group again. Choose **Largest** to find the biggest charges or refunds. Open a transaction to check its details and use the back link to return to the same list. Use **Edit plan** to change targets.

**Flexible spending left** covers a separate limit for costs such as food, local transportation, memberships and household purchases. It deducts pending charges as well as posted spending. Select **View spending** to check those entries or **What’s included?** in a future month to compare the limit with all planned spending.

| Group | How it works |
| --- | --- |
| Total Income | Salary and other income. Posted income excludes estimates. |
| Savings | IRA, emergency and other savings targets plus Vacation and Charity. Posted activity shows flights, hotels and giving. Savings transfers stay excluded. |
| Bills | Utilities, communications, memberships and insurance. |
| Housing | Rent and other housing costs. Hotel stays use Vacation. |
| Food and Groceries | Groceries, dining and coffee. |
| Transportation | Car and fuel targets. Actuals include transit and taxis. |
| Education | Per-child targets and a household total for posted costs. |
| Other | Household purchases includes personal shopping. Personal & lifestyle covers haircuts, salons and spas. Shared expense repayments, taxes, fees and miscellaneous expenses count in the group without separate targets. |

### Review actuals by subcategory

Maal uses the ledger category first. For shared categories it also checks available details, such as a fuel label on a transportation charge. **Group only** means the transaction already counts in the total. A school payment, for example, counts once under Education even if the child is unknown. Use the dropdown next to the payment to select a child or return it to **Group only**. The selection saves immediately and leaves the reporting category and budget targets unchanged.

Use the period menu inside a group to review a full year. For years without a simple plan, open **Budget groups** in the household budget. Earlier years can be reviewed without setting new targets.

[Desktop breakdown](docs/screenshots/posted-groups.jpg) · [Phone breakdown](docs/screenshots/posted-groups-phone.jpg)

The annual fund cards track **Education**, **Vacation** and **Insurance & giving** across months. The last card also tracks posted taxes and fees. The cards reuse amounts in the plan without charging them twice.

You can designate an allowance account for the year. Its personal purchases count against that allowance once. Own-account transfers and card payments remain outside spending.

![Simple household budget in a temporary workspace with amounts hidden](docs/screenshots/simple-budget.jpg)

[Phone layout](docs/screenshots/simple-phone.jpg) · [Desktop editor](docs/screenshots/plan-editor.jpg) · [Phone editor](docs/screenshots/plan-editor-phone.jpg)

### Detailed category limits

For years without a simple plan, you can set separate category limits.

1. Open **Monthly budget**, choose **Household** and select the starting month. Use **Edit limits** to enter monthly USD amounts. The workspace starts without limits.
2. Apply the edited categories to one month, the remaining months through December, or the whole calendar year. A household limit replaces the sum of older lines for that category and month. Enter zero for no allowance or clear the field to fall back to the underlying plans. Individual reporting views keep their own plans.
3. Choose **Compare all 12 months** to spot expensive months. Select **Year to date** for the budget through the current month, including that month's full allowance. **Full year** compares all twelve limits with spending so far. Future months have no actuals.
4. Select an actual amount to inspect posted charges and refunds. The **Over budget** filter shows categories with negative balances. Spending without a limit still counts. For occasional bills, compare the annual total or adjust the payment month.

Household actuals exclude hidden accounts, pending entries, transfers, investments and unresolved activity. Merchant refunds offset their original category. **Reconcile to Maal** shows business expenses and general reimbursements separately so you can compare with net spending. Incomplete imports can understate spending.

![Monthly budget and category limits in a temporary workspace with amounts hidden](docs/screenshots/budget.jpg)

### Emergency fund

On **Overview** in the Household view, look below net worth for months of coverage after credit card payments. This uses current balances even when you select a historical period. Select the figure to open the budget. **Hide amounts** masks the number.

In **Monthly budget → Household**, expand **Emergency fund** and open **Edit essentials**. Choose the bills you would keep paying during a loss of income. A simple plan supplies education and family support including the allowance. Other essentials use existing category limits or your custom emergency amounts. Preview the impact before saving. The regular budget stays unchanged.

Leave the reference month blank to use the current or next saved household plan. Select a month to pin a different scenario. Set a month target and subtract cash already committed to other bills. Expand **Balances** to check the sources and dates.

Coverage divides current liquid balances less reserved cash by monthly essentials. A second estimate deducts outstanding credit card debt. The calculation uses visible checking, savings and debit balances, excludes investments and flags missing or stale data. A missing essential limit needs a budget or a custom amount before coverage can be calculated. No money moves.

![Emergency fund with illustrative settings and amounts hidden](docs/screenshots/emergency.jpg)

## Daily use

Use **Transactions → Rows** to show 100, 200, 300 or all matching entries. The browser remembers the choice. Use **Transfers & duplicates** when a feed or import overlaps existing activity. **Reports → Review tools → History review** lets you revisit older decisions.

In **Plans & history**, create a **Planned income** record with **Work income**, **Historical estimate**, USD and monthly recurrence starting on payday. With one eligible plan, select **Edit** beside the pay amount on Home or Reports. A saved adjustment only changes that payday. **Use plan amount** resets it. Including pay affects the income and cash flow estimates. Bank balances and posted transactions stay unchanged.

**Accounts → Archived setup accounts** offers Restore and Delete. Confirm deletion only for an unused account. Linked records prevent deletion. A disconnected phone mapping for that account is removed with it.

![Account groups and balance dates on a phone with amounts hidden](docs/screenshots/accounts.jpg)

## Check statements and track benefits

Open **Reports → Review tools → Statements & benefits** and select a visible bank account or card.

1. Import a supported checking statement PDF or a complete CSV or Excel export with both `Transaction Date` and `Post Date`. Map either column as the date. Maal retains both dates and compares posted activity over the file's date range. Filtered exports can cause a mismatch. If all lines already match, confirm the exclusions to save the check without adding transactions.
2. For other statements, choose **Add statement** and enter the period and balances. Include debit and credit totals to catch errors that cancel each other out. Enter a card balance owed as a positive amount. Maal rechecks the period after ledger changes. Inspect differences before editing records. A recent bank feed balance may reflect a different cutoff.
3. Choose **Add benefit** to record a deadline or points snapshot. For a recurring credit, enter the current period, limit and a distinctive phrase from a posted credit. Maal uses the higher of detected and manually confirmed usage. Update points, activations and renewal periods yourself. Maal does not sign in to rewards portals or redeem anything.

![Statement checks and example card benefits with amounts hidden](docs/screenshots/statements.jpg)

![Home showing emergency coverage after credit cards with amounts hidden](docs/screenshots/home-coverage.jpg)

Screenshots use a disposable workspace. Nothing is preloaded. Reporting is USD-first. Institution coverage, feed history and statement formats vary. Verify reports and estimates against your original records. For access from a phone, use the [authenticated HTTPS setup](docs/SETUP.md#remote-access).

[Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
