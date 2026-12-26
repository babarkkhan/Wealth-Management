# Investment records

Create or link a visible USD brokerage or IRA account. Select **Investments → Import lots or balances**. Choose the correct account, file type and UTF-8 CSV. Use the exact headers below. Files may contain up to 5,000 rows and 1 MiB. Use ISO dates and plain decimal numbers without grouping separators or currency symbols.

## Open lots

Choose an as-of date. Include **every open lot** for this account as of that day. Each row represents a separate lot. Example with fictional values:

```csv
symbol,description,asset_type,opened,quantity,basis,price
DEMO,Example company,Equity,2024-05-03,2,80.00,48.50
DEMO,Example company,Equity,2025-08-04,1.5,65.00,48.50
```

- `basis` is adjusted total USD cost for that lot, to cents. `price` is per share. Use up to six decimal places for price and quantity.
- Use Equity, ETF, Mutual Fund or Partnership. Keep the description, type and price consistent across lots of a symbol.
- Brokerage snapshots assume taxable holdings. Only confirm Roth status for an actual Roth IRA. Traditional IRA lots are outside this planner.
- Check the preview and repeated rows before saving. One snapshot per account per date is allowed. Undo an incorrect import from **Accounts → Import history** before replacing it.

These snapshots populate the sale planner. Record account balances separately for net worth. Refresh lots after trades or basis changes. A price refresh cannot update lot history. The planner estimates scenarios from available inputs and cannot execute trades. Check cost basis, realized activity and tax assumptions against your own records.

## Historical balances

Choose **Schwab Account Value History** or **Schwab Portfolio Performance** to match the source. Convert its daily ending values to this format, one completed date per row.

```csv
date,value
2025-01-02,1500.50
2025-01-03,1512.75
```

Review the preview before saving. Maal retains source observations and selects one value per date. Account Value History takes priority over performance data. Review flagged differences against the original records. Balance observations never create purchases, sales or income.
