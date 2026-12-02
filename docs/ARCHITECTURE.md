# Architecture

The browser calls a same-origin Flask API. One process owns a memory-only state object protected by a lock. The API returns a revision with each state. Mutations require the revision they were based on, so a stale browser cannot silently overwrite newer work.

```mermaid
flowchart LR
    UI[Responsive browser interface] --> API[Flask API]
    API --> Core[Ledger and category primitives]
    API --> Memory[In-memory demo state]
    CSV[Fictional CSV samples] --> Preview[Preview and duplicate checks]
    Preview --> API
```

`GET /api/state` returns accounts, transactions, groups, revision and computed summary. `POST /api/categorize` validates every selected transaction before updating the batch. `POST /api/import/preview` parses all files without mutation. `POST /api/import/commit` reparses the supplied input, checks the revision, rejects a batch with invalid rows, and adds only unmatched rows. `POST /api/accounts/edit` validates a name, compatible account type and visibility without changing record identity or balances. `POST /api/reset` restores the fictional starting data.

All money is integer cents. JSON amounts returned by the API are cents; CSV amounts are decimal dollar strings. Account balances are signed: assets positive, liabilities negative. Transaction status and accounting kind are separate concepts. Category group headings cannot be selected as transaction categories.

The CSV schema is deliberately small: `date,description,amount`, in that exact order, with ISO dates and signed decimal amounts. Maximum six files, 200 KB per file and 1,000 rows per file; the demo ledger is capped at 10,000 transactions. File contents are not written to disk. Possible duplicates are excluded from commit; identical legitimate transactions need a more advanced reconciliation policy before real use.

The interface uses native controls, labeled inputs, visible focus states, an accessible dialog, an amount-visibility switch and bottom navigation on small screens. User-controlled descriptions are escaped before HTML rendering. Only the boolean amount-visibility preference is persisted in local storage; no financial records are persisted in the browser.

The local host/origin checks are request boundaries, not user authentication. There are no identities, sessions, account credentials, login flows or provider-specific components. Do not deploy this unchanged as a multi-user or public financial application. Persistent storage, user isolation, migrations, backups and a deployment security model are intentionally left to an integrating application.

Allocation combines visible asset accounts with standalone inventory. Linked inventory never adds an account balance again, even when the account is hidden. Account net worth remains an account-only measure.
