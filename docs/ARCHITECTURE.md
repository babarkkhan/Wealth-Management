# Architecture

Maal runs in a single Python process with a responsive HTML, CSS and JavaScript client. A household shares one ledger. Ownership filters affect reporting and do not grant separate permissions.

| Component | Responsibility |
| --- | --- |
| `run.py` and `maal/login.py` | Loopback Waitress launcher, workspace lock, password setup and sign-in, optional trusted proxy |
| `maal/app.py` | Flask routes, origin and session checks, CSRF protection, versioned writes and UI state |
| `maal/vault.py` | Revision checks, AES-GCM encryption, atomic replacement and capacity limits |
| `maal/simplefin.py` | One-use token exchange, read-only fetch scheduling, account mapping and reconciliation |
| `maal/file_import.py` and format adapters | Statement and spreadsheet parsing, validation and preview |
| `maal/classification.py` | Applies active owner rules and checks explicit bank labels, including automatic card payments |
| `maal/duplicates.py` and `maal/transfers.py` | Identity checks, possible repeats and transfer review |
| `maal/valuations.py` and `maal/portfolios.py` | Dated balance selection, source comparisons and holdings |
| `maal/investment_files.py` | Open-lot snapshots and dated balance imports with preview and undo |
| `maal/plan_lines.py`, `maal/flex.py` and `maal/planning.py` | Whole-dollar line allocations, reporting group mappings, planned fund balances and links to scheduled pay |
| `maal/static/` | Browser workspace, reporting, planning, review and preferences |

A fetch stages provider data before a mapping can post it. Balances, posted activity and positions are separate observations. Repeated fetches reuse provider identities. A second legitimate purchase can share a date and amount with the first. Ambiguous cases remain available for review.

Classification and pairing answer different questions. A card issuer can confirm receipt of a payment before the checking account reports its withdrawal. The credit can already be classified as a transfer. Pairing links two postings when the matching checks pass or the owner confirms the match. Both postings remain in the ledger.

The ledger is a bounded encrypted document with a 16 MiB plaintext limit. One process serializes mutations. This design suits a personal installation. It does not provide multi-tenant isolation, distributed coordination or automatic backup. [Operations and privacy](SETUP.md) cover the deployment boundary.
