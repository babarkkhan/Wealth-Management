# Roadmap

## Available today

- [Amazon receipts](RECEIPTS.md) with automatic categories, a review queue, multi-order import, label rechecks, owner-only Gmail setup, one-time approval via API and reversible item allocations.

- [Read-only bank sync](SIMPLEFIN.md), manual statement imports, repeat detection and [automatic card payment recognition](SIMPLEFIN.md#automatic-card-payments).
- [Household budgets](../README.md#set-a-household-budget) with linked monthly and annual targets, expandable groups, annual funds, pay estimates and [emergency coverage](../README.md#emergency-fund).
- [Posted activity by subcategory](../README.md#review-actuals-by-subcategory) for current and past years, with optional refinements for individual transactions.
- Net worth history, [investment lot imports](INVESTMENTS.md) and [tax planning](TAX_PLANNING.md).

## Ideas for contributors

- Add tests for more card payment labels, including similar-looking reversals that should stay in review.
- Explore carrying unused everyday money into next month and scheduling multiple bills per fund.

See the [changelog](CHANGELOG.md) for released features. Potential contributions include more statement layouts with fictional fixtures, links from a statement difference to the individual postings involved, recurring benefit periods, additional investment export adapters and broader accessibility testing.

Keep the local workflow usable without signing up for external services. New bank integrations should be opt-in, read-only and independently testable without real credentials.
