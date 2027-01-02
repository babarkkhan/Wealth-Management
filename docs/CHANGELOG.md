# Wealth Management changelog

## 2027-01-02 - Monthly budget

- See the amount left or over for each spending group. Choose **Over budget** to focus on groups above their monthly limit.
- Open a group or subcategory to check individual charges, refunds, dates and accounts. Sort by **Largest** or **Newest** and return from a transaction without losing the selection.
- Income and savings appear separately. Spending groups use posted activity. The flexible spending limit also accounts for pending charges.

## 2027-01-02 - Everyday workspace

- Overview puts cash flow and recent activity alongside net worth on wide screens. Chart ticks now follow the plotted values as the card resizes.
- On phones, open **Filters** beside transaction search. Available purchase and posting times remain separate. When neither is available, expand the timing note for details.
- Select any part of an account row to manage it. Open **Transfers & duplicates → Assign / review accounts** to see transfer approvals.
- Planning pages share navigation on desktop and mobile. Settings groups personal preferences and backups separately from integrations. Merchant review, investment imports and review queues use more of the available width.

## 2027-01-02 - Reports

Read cash flow, income and net spending together for the selected dates. Open **Review & data quality** for transaction checks, balance differences and Amazon receipts. On phones, breakdown rows show each share below the amount. A single debt fits in one row in **Both** mode. A successful date change clears an earlier date request error.

## 2026-12-29 - Repository rename

Use the new Wealth-Management URL for fresh clones. Existing users can run `git remote set-url origin https://github.com/babarkkhan/Wealth-Management.git`. The application and storage format are unchanged.

## 2026-12-29 - Amazon orders across multiple shipments

- Reconcile a combined charge from verified shipment totals and match separate charges when a combined email contains independent orders. Keep uncertain splits and duplicate charges in review.
- Extended automatic matching now checks competing charges within its posting window. An optional second delivery location requires an exact recipient line.

## 2026-12-29 - Automatic Amazon categories

- Turn on [automatic matching](RECEIPTS.md#automatic-matching) for new orders, shipments and full refunds on one payment account. Maal uses item details or a clearly recognized product type.
- Reports counts exceptions separately from receipts waiting for the bank. Check an uncertain match, revise its categories or unlink a previous decision on desktop or mobile.

## 2026-12-29 - Match a receipt when a charge posts

- The [receipt API](RECEIPTS.md#one-time-approval-api) can now approve one pending Amazon purchase on one account. The Gmail worker retries without needing another email. Other purchases can stay in review.
- Multiple charges, competing receipts, cancellations and split shipments still require review. Undoing a link leaves it unlinked.

## 2026-12-29 - Receipt recovery and personal Gmail connections

- Read whole prices, one-decimal totals and tiny rounding differences in Amazon emails. Separate orders when each has its own number and total.
- Recheck labeled mail after a parser update. Keep reviewed allocations, ignored receipts and original bank postings intact. Subject hints help identify emails that omit item prices.
- Replace the Google client for the same mailbox after verification. [Personal mode](RECEIPTS.md) avoids the seven-day testing limit for a single owner.

## 2026-12-28 - Amazon receipts

- [Import Amazon emails](RECEIPTS.md) in Reports or connect a Gmail label. Review orders, shipments, cancellations and refund evidence alongside existing bank activity.
- Split purchases and refunds by product. Apply exact allocations to spending and budgets, search by item, remember corrections and unlink at any time.

## 2026-12-27 - A simpler monthly plan

- Compare the flexible [monthly spending limit](../README.md#monthly-spending-limit) with all planned spending. The current month shows what remains after posted and pending charges.
- Edit child names in Education. Customize the allowance and manage optional balances and bill dates in Settings.
- Housing and Personal & lifestyle have clearer labels. Personal shopping rolls into Household purchases. Older plans keep their totals, and detailed categories remain available in Reports.

## 2026-12-27 - Posted spending by subcategory

- [Open a budget group](../README.md#review-actuals-by-subcategory) to compare planned and posted amounts and filter the underlying transactions. You can review older years without creating a budget.
- Maal assigns a subcategory when the evidence is clear. Less specific transactions still count once in their parent group. You can refine a shared category on a single transaction, including a school payment for a specific child.

## 2026-12-27 - Monthly and annual budget editing

- [Edit either column](../README.md#set-a-household-budget) in whole dollars and see the other update instantly. Hide one column on smaller screens.
- Start with eight groups. Expand a group to change the split or adjust how many children share the education budget.
- Compare planned amounts with posted activity and inspect the underlying transactions without changing their categories.

## 2026-12-27 - A simpler household budget

- Set one everyday limit and keep detailed categories for reporting. See how posted purchases, pending charges and refunds affect what's left.
- [Edit income, travel and retirement](../README.md#set-a-household-budget) for a month, the rest of the year or all twelve months. Preview the impact before saving.
- Track planned balances for education, travel and other annual bills. Check the next bill against its due date and optionally exclude earmarked cash from emergency coverage.

## 2026-12-27 - Automatic card payments

- Recognize common posted autopayment credits as transfers during bank sync and file imports. Existing classifications stay unchanged.
- [Check card mapping and matching](SIMPLEFIN.md#automatic-card-payments) to keep the payment out of income and avoid counting the purchase twice.

## 2026-12-27 - Simpler daily views

- Edit a single payday estimate on Home or Reports and restore the recurring amount at any time. The ledger stays unchanged.
- Home now collapses debt details by default, highlights negative recent activity in red and removes deadline notices. Fixed a caption that could show markup and a value while amounts were hidden.
- Transactions starts with 100 rows. Choose 200, 300 or All and Maal remembers the selection in this browser.
- Accounts groups balances once. Restore or permanently delete an unused archived setup account after confirmation. Linked records block deletion.
- Find transfer and duplicate checks in Transactions. Statement checks, manual benefits and historical review are under Reports → Review tools. Removed the coverage map and repetitive rule explanations.

## 2026-12-26 - Emergency coverage on Home

- Check how many months of essentials your current cash covers after reserves and credit card payments. Select the figure below net worth to review your household budget.

## 2026-12-26 - Emergency fund

- See how many months of essentials your liquid accounts cover, including a second estimate after card debt.
- Choose essentials, preview changes, reserve cash and set a target without editing the regular budget. Check the balance dates directly in the editor.

## 2026-12-26 - Household budgets

- Set monthly category limits in one edit. Apply changes for one month, through December or across a calendar year without duplicating older plans.
- Compare the twelve months, check year-to-date and annual progress, and open the charges behind a category total on desktop or mobile.
- See business costs and general reimbursements separately from household spending.

## 2026-12-26 - Shared expenses

- Record outgoing shared expense repayments under Home. Incoming reimbursements still reduce spending. Existing entries keep their categories.

## 2026-12-26 - Statements and card benefits

- Check posted transactions against supported statements and activity exports. Home flags differences as the ledger changes.
- Match each imported line to at most one existing posting. Repeated purchases and withdrawals keep their own places in the ledger.
- Track card credits, renewal dates, activation deadlines and points in **Statements & benefits**.

## 2026-12-26 - Federal tax planning

- [Plan a joint US federal return for 2026](TAX_PLANNING.md). Check income, exclusions, family credits, payments and direct Roth eligibility.
- Track each spouse's contributions separately from conversions. Review dates, sources and uncertain deposits before including them.
- Preview a change without writing to the ledger. A corrected deposit reopens its tax decision.

## 2026-12-26 - Self-hosted release

- The app now saves your ledger between sessions. Set a local password on first launch or use a trusted HTTPS proxy. Existing clones should [reinstall dependencies and restart](../README.md#upgrading).
- [Connect SimpleFIN](SIMPLEFIN.md), map each account once and review exceptions. Bank sync and manual imports work together.
- Review merchants in groups, build a monthly budget, check historical coverage and explore how balances change over time.
- Import open lots and historical balances from CSV. Compare sale scenarios with optional paper-market quotes. The planner cannot place trades.
- Added an installation test that connects a simulated bank, restarts Maal and checks a repeat sync.

## 2026-12-25 - Historical balance sources

- Record account value history separately from performance figures that may include accrued income.
- Keep large differences visible even when the feed supplies the selected balance. Adapters can assign an overnight update to its valuation date without losing the original observation.

## 2026-12-25 · Balance reconciliation and a clean start

- Start with an empty workspace. Create an account and enter dated balances directly from the interface. The generated account history and holdings have been removed from startup. The screenshots illustrate a populated workspace.
- Record competing observations for the same account and date. Statements, closing values, position snapshots and feed estimates retain their own records. The dashboard selects one and flags large discrepancies.
- The history chart and table use dates shared by visible accounts. Change is measured against the previous comparable observation.
- The lot calculator is now an extension for applications that supply holdings. The starter has no preloaded positions.
- [Read the design decisions](ARCHITECTURE.md) and [try an example](../examples/activity.csv).

## 2026-12-25 · Chart and lot examples

- Explore two years of fictional account balances in a chart or a daily table. Choose a range, inspect a date and compare the latest day with the whole period. The browser remembers your view.
- Compare two purchase lots in Investing. Change the share count to preview proceeds and a gain or loss at a fixed example price. The demo cannot trade or calculate tax.
- Hidden accounts drop out of both history and lot selection. Missing balances leave the history unavailable so gaps cannot appear as losses.
- See [desktop and phone previews](../README.md) with amounts hidden. The repository now uses the name **Wealth Management - Maal**.

## Earlier in December 2026

- Edit account names and compatible types from Accounts.
- Hide accounts consistently across summaries, transaction lists and review.
- Show investment activity separately from everyday transactions.
- Group allocation into liquid bank accounts, investment accounts and other assets.
- Include standalone fictional asset inventory without duplicating linked accounts.
- Remember the amount-visibility preference and reduce repetitive interface text.
- Extend API and browser-script tests; run them on Windows and Linux in CI.

The original demo used fictional records and CSV imports only. The [current setup](../README.md#run-locally) includes persistent storage, owner login, additional import formats and optional read-only sync.
