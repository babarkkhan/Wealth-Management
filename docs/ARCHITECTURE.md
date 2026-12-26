# How Maal calculates a balance

A ledger answers what moved. A valuation answers what an account was worth at a particular time. Maal records them separately so a transfer, purchase or price change cannot silently count twice.

```mermaid
flowchart LR
    CSV[CSV files] --> Preview[Validate and check overlap]
    Preview --> Ledger[Classified transactions]
    Ledger --> Spending[Spending and cash flow]
    Sources[Dated observations] --> Selection[Select by account, date and source]
    Selection --> History[Net worth history]
    Selection --> Review[Balance differences]
```

## Choosing a value

[The reconciliation function](../maal/valuations.py) keeps one selected observation per account and date. The latest revision of each source is considered. The original observations stay available in the workspace.

| Priority | Completed date | Current date |
| --- | --- | --- |
| 1 | Account value history | Account value history |
| 2 | Statement | Statement |
| 3 | Feed estimate | Positions |
| 4 | Performance value | Feed estimate |
| 5 | Positions | Performance value |

The account list uses each account's newest selected value. History uses only dates shared by all visible accounts. The table compares successive observations, which may be several days apart. Missing data never becomes a zero balance. The chart spaces observations evenly.

Differences against an independent source appear when the absolute gap reaches both 10,000 cents and 1% of the reference. The absolute threshold works even at a zero balance. Manual entries compare by valuation date. An adapter calling `reconcile` can supply a market date and a feed's `compare_on` field. For an overnight update, point to the applicable prior closing date. Use `None` when the observation is incomparable. This changes comparison only. Set a feed's `valuation_date` when the day the value represents is known. This selects the correct day in the chart while keeping the receipt date in the original record. Alerts include the observation, reference and signed difference. A performance figure may include accrued income, so keep it separate from the account balance.

## Data and API

The browser uses a same-origin Flask API. One process owns a lock and an in-memory workspace. Each write checks the revision so stale clients must refresh. Browser preferences remember amount visibility and chart settings.

| Endpoint | Responsibility |
| --- | --- |
| `GET /api/state` | Return balances, observations, differences, activity, categories, summaries and revision. |
| `POST /api/observations` | Create an account or append a dated balance and recompute valuations atomically. |
| `POST /api/accounts/edit` | Update a name, compatible type or visibility while preserving account identity. |
| `POST /api/import/preview` | Validate multiple files without changing the ledger. |
| `POST /api/import/commit` | Reparse, reject invalid batches and add only unmatched activity. |
| `POST /api/categorize` | Validate the whole selection before assigning a category. |
| `POST /api/reset` | Clear the default workspace. |

Money is held in integer USD cents. Enter amounts as decimal dollar strings. Assets are positive and debt owed is negative. Refunds keep the original expense category. Reimbursements offset spending. Transfers and securities movements stay separate from spending. Linked inventory is counted once.

The CSV header is `date,description,amount` in that order. Use ISO dates and signed amounts. A batch accepts up to six files of 200 KB and 1,000 rows each. The workspace limits transactions and balance observations to 10,000 each. Duplicate checks compare account, date, normalized description and amount. Identical legitimate purchases can collide and changed descriptions can evade a match.

## Extending the project

A custom `create_app(initial)` factory can supply example inventory or lots. For the illustrative calculator, supply lots of one security with `account_id`, `name`, `acquired`, whole `shares` and per-share `unit_cost` and `price` in cents. It estimates gross proceeds and gain or loss before fees and tax.

The public app runs on loopback with no account credentials. Its request checks do not establish user identity. Hiding amounts changes presentation only. Persistent storage, access control, migrations and backup recovery are responsibilities of a deployment.
