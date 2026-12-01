# Demo scope and data handling

This starter uses fictional records and memory-only state. It has no user authentication or persistent financial storage. The supplied launcher binds to loopback and the API rejects non-loopback Host headers and cross-origin writes. These boundaries do not make it a production or shared-host application.

Do not use real financial data or expose the development server publicly. Build an appropriate storage, access-control and recovery design first. Amount hiding only changes displayed text; it does not remove amounts from API responses or process memory.

Use private GitHub vulnerability reporting for a suspected vulnerability if available. Do not post sensitive records, credentials or exploit details involving someone else's system in a public issue.
