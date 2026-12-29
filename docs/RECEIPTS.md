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

   Apply **Wealth/Amazon** and include existing matches for history. Archiving and marking read are optional after previewing. Keep delivery notices, passcodes, security alerts and promotions out. Inspect refund messages before labeling them. Refund formats vary and require review.

2. In **Gmail settings**, save the exact trusted forwarder for inline forwards. Direct Amazon senders need no forwarder. Leave automation off to start.
3. Create a dedicated [Google Cloud project](https://console.cloud.google.com/), enable Gmail API, configure the OAuth consent screen and add your Gmail account as a test user if using external testing. Create a [Web application client](https://developers.google.com/identity/protocols/oauth2/web-server). Register exactly the redirect URI displayed in Maal, including the port for loopback. Keep client credentials out of source control. Google can expire refresh tokens for external testing projects after seven days.
4. While signed into Maal, enter that client ID and secret in **Connect with a Google web client**, and grant access to the mailbox containing the label. Use **Sync now** or leave the server running for 15-minute checks. Backfill processes up to 40 new messages per check. Use **Retry skipped** after fixing a sender or parser issue.
5. For optional automation, enter the full recipient line, including the city and state exactly as shown, and choose a USD payment account. Configure these before importing. Auto-allocation requires a Gmail shipment with a matching recipient, a single uncontested exact amount on the selected account within four days, recognized product categories and an existing Household purchases posting. It is for households with a unique recipient line. Anyone sharing that line should use review mode. Changes to those identity settings leave existing evidence for review.
6. Disconnect in Maal to stop sync and request revocation. Verify revocation in your Google account if disconnected offline. Google consent credentials are stored in a separate encrypted file. Local disconnection keeps imported evidence and allocations. Old encrypted backups can retain earlier data.

## Limits

The first parser targets English Amazon confirmations with an order number, quantities and monetary amounts. It uses the original message date. A shipment takes priority over the order summary. Cancellations block automatic matches when known. Delivery messages add no purchase. Repeated message IDs and duplicate receipt events are skipped. For identical shipments or combined charges, check the bank posting and enter the verified item breakdown manually. Use the existing receipt for the combined charge and ignore the redundant evidence.

The suggested split distributes the difference between listed prices and the total proportionally, with spare cents assigned by largest remainder. This is an estimate of the allocation. Check gift cards, credits, taxes and discounts. Foreign currency receipts require manual USD allocations. Unsupported or missing receipts leave existing categories in effect. Maal keeps structured evidence, product titles and message references in encrypted storage. It discards raw email bodies. Product names and order references are private.

The optional Gmail worker uses the same single application process as bank sync. Keep access logs free of callback query strings. Keep the app and its backups private.
