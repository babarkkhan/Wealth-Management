# Connect your bank with SimpleFIN

Start [Maal](../README.md#run-locally) and sign in. Each installation needs its own connection. [SimpleFIN Bridge](https://bridge.simplefin.org/simplefin/create) is a separate service. Check institution support and current pricing there before subscribing.

![Empty bank connection screen](screenshots/connect.jpg)

## First sync

1. Open **Accounts → Connections**. Choose **Open SimpleFIN**. Sign up or sign in at SimpleFIN, link the institutions you want and complete any bank verification there.
2. Create an app connection for Maal in SimpleFIN. Copy its **Setup Token**. Keep your bank password on the provider's site. Keep the token out of terminals, chat, screenshots, configuration files and Git.
3. Back in Maal, choose **Paste Setup Token**, paste it once and select **Connect SimpleFIN**. Maal exchanges it for read-only access using the [SimpleFIN protocol](https://www.simplefin.org/protocol.html) and encrypts the result on this installation.
4. Select **Fetch now** if a fetch has not already started. Check **Last successful fetch**. If **Automatic import off** appears, select **Enable automatic import**.
5. For each feed, choose **Create / link**. Select the existing destination if you imported this account earlier. Otherwise choose **Create a new Maal account from this feed** and give it a recognizable name. Check the account type and sign before choosing **Save link and process records**. Each real account needs its own destination.
6. Check a posted purchase, a deposit and the latest balance against your bank. Open **Review exceptions** for any held records. Review categories under **Transactions**. A legitimate repeat purchase can look like a duplicate.

## Check the sign

Keep the provider sign for checking, savings and investment balances. For a credit card, Maal subtracts **positive debt owed** from net worth. If an ordinary amount owed appears negative at the provider, choose **Reverse negative card debt to positive debt owed**. Do not infer the convention from an overpaid card. The sign control changes the balance only. Transaction amounts retain their bank signs.

## Automatic card payments

Map the account as a **credit card**. On import, Maal recognizes a posted positive credit when its full description combines “Autopay” or “Automatic payment” with “received” or a thank-you acknowledgement. For example, **Autopay received** becomes **Transfers**. This works with SimpleFIN and file imports, even when optional AI review is off. Active saved rules take priority.

The purchase still counts as spending. The payment credit adds no income. The rule leaves debits, generic “Payment” labels and reversals alone. A bank correction to the amount or date reopens review.

Check the corresponding checking-account withdrawal under **Transactions → Transfers & duplicates**. Classifying the credit alone does not prove which withdrawal funded it. If your issuer uses a different description, review it in **Transactions**. You can assign a category to a group under **By merchant**.

## What happens next

- Maal asks for the last 45 days of posted transactions and the balances returned by the feed. Pending transactions are excluded. The provider may supply less history. Use **Import files** for older records and verify overlap in the preview.
- While running, Maal schedules a fetch roughly every two hours with a small random delay. Manual fetches have a one-hour cooldown. Maal caps attempts at 20 per rolling 24 hours. Banks can update much less frequently. A successful fetch can return unchanged data.
- Mapping controls automatic posting. Unmapped records and possible duplicates can wait for review. Hidden accounts keep syncing. Confirm your account currency and type. The new-account workflow targets USD.
- Holdings depend on the institution. Use [investment CSVs](INVESTMENTS.md) for open tax lots and historical values.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Token rejected | Generate a fresh one-use Setup Token for this installation. Use the entire token, without quotes. |
| No accounts appear | Check SimpleFIN's bank status and authorization, then the last attempt and next allowed fetch. The server needs outbound HTTPS. |
| Accounts appear but activity is missing | Check mapping, automatic import, review exceptions, hidden accounts, date filters and whether the bank has posted the activity. |
| Stale balances | Compare the bank's balance date with the last fetch. Check whether a verified historical observation takes priority. |
| Need to stop syncing | Open **Sync limits & connection settings → Disconnect** and revoke that app connection at SimpleFIN. Existing ledger entries remain. |

If a token or access URL leaks, revoke the connection at SimpleFIN. Never post the URL or a raw provider response in an issue.
