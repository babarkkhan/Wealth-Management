# Amazon receipts

Use **Reports → Amazon receipts** in the household view. The receipt list covers all visible USD accounts and dates. Coverage measures the share of posted purchase dollars allocated. Refunds reduce net spending separately.

![Receipt review with figures hidden in an illustrative workspace](screenshots/receipts.jpg)

[Phone layout](screenshots/receipts-phone.jpg)

## Start with a file

1. In Gmail, open an Amazon shipment or order confirmation, select the message menu and choose **Download message**.
2. In **Import emails**, choose or drop up to 24 .eml files within 2 MB combined, or paste an inline forward including its original From, Date and Subject lines. The individual message limit is 1.5 MB.
3. Open **Review**. Check the recipient, original date, item quantities and the posted bank record. The check mark identifies exact amount candidates. Different purchases can cost the same.
4. Assign a category per product. **Remember this product** stores the category for its normalized title. **Suggest with AI** asks for confirmation before sending shortened titles to the configured OpenAI service. Skip it for sensitive items.
5. Assign each item to a charge. You can add or remove rows and split an order across several postings on one account. Use positive values for both purchases and credits. Every posting must balance exactly to the cent.
6. Confirm the allocation. Find the purchase by title in Transactions. Use **Linked orders → Details → Unlink** to reverse the allocation before adjusting it.

No bank records are created. Each original posting stays intact for balances, exports, duplicate detection and statement reconciliation. Budgets and spending summaries use the allocated amounts. If a posting changes, check the link and relink as needed.

## Optional Gmail setup

Use a dedicated mailbox if you need mailbox isolation. [Gmail read-only access](https://developers.google.com/workspace/gmail/api/auth/scopes) covers the mailbox. The app queries the exact **Wealth/Amazon** label and checks individual message labels before parsing. Maal never archives, deletes or marks mail read.

1. Create that label in Gmail. Test searches first, then [create filters](https://support.google.com/mail/answer/6579). For direct confirmations, use this search in **Has the words**.

   ```
   {from:shipment-tracking from:ship-confirm from:auto-confirm from:order-update} from:amazon.com {subject:ordered subject:shipped subject:cancelled subject:canceled}
   ```

   For inline forwards, use the actual forwarding address in **From**, then use the following query in **Has the words**.

   ```
   {subject:ordered subject:shipped subject:cancelled subject:canceled} {"auto-confirm" "shipment-tracking" "ship-confirm" "order-update"} "amazon.com"
   ```

   Apply **Wealth/Amazon** and include existing matches for history. Archiving and marking read are optional after previewing. Keep delivery notices, passcodes, security alerts and promotions out. Inspect refund messages before labeling them. Only labeled messages reach Maal.

2. In **Gmail settings**, save the exact trusted forwarder for inline forwards. Direct Amazon senders need no forwarder. Leave automation off to start.
3. Create a dedicated [Google Cloud project](https://console.cloud.google.com/), enable Gmail API, configure the OAuth consent screen and add your Gmail account as a test user if using external testing. Create a [Web application client](https://developers.google.com/identity/protocols/oauth2/web-server). Register exactly the redirect URI displayed in Maal, including the port for loopback. Keep client credentials out of source control. Google can expire refresh tokens for external testing projects after seven days.
4. While signed into Maal, enter that client ID and secret in **Connect with a Google web client**, and grant access to the mailbox containing the label. Use **Sync now** or leave the server running for 15-minute checks. Backfill processes up to 40 new messages per check. Use **Retry skipped** after fixing a sender or parser issue.
5. For optional automation, enter the full recipient line, including the city and state exactly as shown, and choose a USD payment account. Use review mode if several people share that recipient line. Changes to the sender or recipient leave existing evidence for review.
6. Disconnect in Maal to stop sync and request revocation. Verify revocation in your Google account if disconnected offline. Google consent credentials are stored in a separate encrypted file. Local disconnection keeps imported evidence and allocations. Old encrypted backups can retain earlier data.

## Owner-only Gmail setup

For one Google account, use [Personal mode onboarding](https://console.cloud.google.com/auth/overview/personal) while signed in as the mailbox owner. This replaces step 3 above. Choose Web application, use the exact Maal redirect URI and enable Gmail API in the new project. Maal requests Gmail read-only. [Google limits this client to its creator](https://support.google.com/cloud/answer/15544987) and exempts it from the seven-day testing expiry. Other causes of token expiry or revocation still apply.

Existing external apps cannot switch to Personal mode. While the previous connection still works, create a new Personal client, then use **Gmail settings → Replace Google client**. Enter the credentials directly in Maal and grant access once. Maal checks the mailbox identity, label and refresh token before switching. It requests revocation of the previous project's grant. Use separate projects dedicated to this integration. If the old grant has already expired, disconnect it first.

## Automatic matching

In **Reports → Amazon receipts → Gmail settings**, choose a payment account, choose a mode and save.

If you use a second delivery location, enter the complete second recipient line from a trusted receipt. The name must match the primary name. Only the exact location entered qualifies. Leave it blank to keep other locations in review.

- **Review every receipt** keeps general automation off. One-time approvals still run.
- **Itemized shipments only** requires recognized products, a unique exact charge within four days and a Household purchases posting.
- **Clear orders, shipments and full refunds** processes new receipts. A confirmed recipient and one uncontested, exact posted Amazon transaction on the selected account are required. The bank date can be two days before through ten days after the email date.

Maal uses saved product choices and local category rules. When item prices are missing, an exact, recognized subject label can classify the entire charge. A full refund with one matching, linked purchase reverses the same categories. Manual category edits, conflicting evidence, split payments, partial refunds and unclear products require review.

For several shipments on one charge, Maal checks that the shipment totals add up exactly and that their contents agree with the order. It uses the shipment amounts for the split. Separate charges in one delivery can qualify when both orders have distinct bank amounts, matching dates and compatible product labels. A combined confirmation with separate order numbers requires an independently verified shipment for each automatic match. A repeated amount inside the matching window still needs review. Older matches and manual holds stay intact.

**Waiting for sync** holds clear receipts until the bank posts. Each complete Gmail check retries even without new mail. Check **Needs review** for exceptions, including a missing posting after the matching window. **Linked orders** lets you inspect or undo matches. A later shipment that conflicts with an automatically linked order triggers review. Unsupported emails are counted in Gmail settings.

## Rechecking receipts

![Masked example of Gmail receipt controls](screenshots/receipt-settings.jpg)

Choose **Gmail settings → Recheck label** after a parser update. Maal reads up to 40 labeled messages per pass. Use **Sync now** until the history queue clears or wait for scheduled checks. Rechecks preserve ignored and linked records. Keep auto-allocation off for manual review. An order email with distinct order numbers needs an explicit total in each block.

## One-time approval API

If a verified Gmail order or shipment has a product hint and a USD total but the payment has yet to post, you can choose one category for the entire purchase. This is an API feature. The general automatic allocation switch can stay off.

1. Use the signed-in app session and read `GET /api/receipts`. Choose an offer with an empty `matches` list, a verified recipient and a `hint`. Check the order details yourself before approving. Choose a category from `choices` and a visible USD account ID from the account list.
2. Use the same JSON request, CSRF token and current `If-Match` revision as other edits. Send `POST /api/receipts` with `{"action":"approve","event":"<offer id>","account":"<account id>","category":"<category>"}`. Read `approved` on the next GET to verify. Send `{"action":"revoke","event":"<offer id>"}` to withdraw approval before matching.
3. Leave Gmail sync connected. Every complete receipt check retries pending approvals, even when no mail arrived. Maal requires exactly one eligible posted Amazon expense on the selected account for the exact amount from two days before through 30 days after the receipt. One matching shipment may supersede its order. A cancellation, refund notice, split shipment, competing receipt or ambiguous charge stops the match.

A successful match uses up the approval. You can unlink it in Reports. It creates no posting or product rule. Manual receipt allocation or ignoring an order also clears the approval.

## Limits

The parser targets English Amazon confirmations with an order number and monetary amounts. It uses the original message date. Shipment evidence takes priority unless the bank billed the order as a whole and the shipments reconcile. Cancellations block automatic matches when known. Delivery messages add no purchase. Repeated message IDs and duplicate receipt events are skipped. For unresolved combined charges, check the bank posting and enter the verified item breakdown manually. Use the existing receipt for the combined charge and ignore redundant evidence.

The suggested split distributes the difference between listed prices and the total proportionally, with spare cents assigned by largest remainder. This is an estimate of the allocation. Check gift cards, credits, taxes and discounts. Foreign currency receipts require manual USD allocations. Unsupported or missing receipts leave existing categories in effect. Maal keeps structured evidence, product titles and message references in encrypted storage. It discards raw email bodies. Product names and order references are private.

The optional Gmail worker uses the same single application process as bank sync. Keep access logs free of callback query strings. Keep the app and its backups private.
