# Contributing

Use fictional data only in source, fixtures, screenshots, issues and pull requests. Never include financial exports, account numbers, credentials or operational configuration.

For each user-facing update, add a dated entry to [the changelog](docs/CHANGELOG.md). When a pictured screen changes, capture it again from a disposable example workspace with amounts hidden. Inspect each image before submitting.

Run the Python tests and JavaScript syntax check before submitting a change. Add tests for accounting invariants, batch atomicity or parsing boundaries when changing those behaviors. Describe what works today separately from future roadmap items.

Keep changes independent of any particular household, institution or identity provider. Keep category labels understandable, amounts represented exactly, and uncertain records visible for review. Any new dependency should have a clear purpose and a compatible license.
