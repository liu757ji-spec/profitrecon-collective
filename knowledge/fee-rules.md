# Fee-rule knowledge seed — ProfitRecon Collective

Seed documents for the Meko knowledge base (`knowledgebase_upload_document`).
One chunk per platform/rule so `context_search` retrieves the single rule an
agent needs instead of stuffing this whole file into a prompt. Rates are
public list rates as of 2026-12 and change often — every chunk carries a
"verify" note; the reconcile agent treats retrieved rules as *explanations*
for a settlement, never as inputs to arithmetic (money comes from the
export itself, computed with Decimal).

---

## Etsy — transaction fee
Platform: etsy. Rule: 6.5% transaction fee on item price + shipping charged
to buyer. Listing fee $0.20 per listing (4 months). Verify: etsy.com/legal/fees.
Reconciliation note: export column "Marketplace Fee" usually bundles
transaction + regulatory fees; a mismatch vs 6.5% alone is expected, not an
exception, when regulatory fees apply.

## Etsy — payment processing (Etsy Payments, US)
Platform: etsy. Rule: 3% + $0.25 per order (US). Rates differ by seller
country. Verify: etsy.com/legal/etsy-payments.
Reconciliation note: processing is withheld from payout, so net received =
gross − transaction fee − processing − shipping label cost − refunds.

## Etsy — shipping labels
Platform: etsy. Rule: label cost is charged to the payment account, separate
from shipping charged to buyer. Reconciliation note: "Delivery Charge" in an
export may be buyer-paid shipping, not label cost — map carefully; confusing
the two is the most common false mismatch.

## Shopify — payment processing (Shopify Payments, US Basic)
Platform: shopify. Rule: 2.9% + $0.30 per online card order on Basic;
lower on higher plans. No additional transaction fee when using Shopify
Payments. Verify: shopify.com/pricing.
Reconciliation note: payout reports net per payout batch, not per order —
match orders to payouts by date window before flagging mismatches.

## Shopify — third-party gateway
Platform: shopify. Rule: using an external gateway adds a Shopify
transaction fee (2.0% Basic / 1.0% / 0.5% by plan) on top of gateway fees.
Reconciliation note: two fee lines for one order is normal here.

## eBay — final value fee (most categories, US)
Platform: ebay. Rule: ~13.25% of total sale (item + shipping + tax) plus
$0.30 per order for most categories; some categories lower. Verify:
ebay.com/sellercenter/fees.
Reconciliation note: fee base includes sales tax collected, so fee ÷ item
price looks higher than the headline rate — explain, don't flag.

## Amazon — referral fee
Platform: amazon. Rule: referral fee typically 15% for many categories
(varies 8–45% by category), plus FBA fulfilment/storage if applicable.
Verify: sellercentral.amazon.com fee schedule.
Reconciliation note: settlement reports aggregate two weeks; refunds claw
back referral fee minus a refund administration fee (lesser of $5 or 20%
of referral fee).

## Stripe — standard processing (US)
Platform: stripe. Rule: 2.9% + $0.30 per successful card charge.
International cards +1.5%, currency conversion +1%. Verify: stripe.com/pricing.
Reconciliation note: fees are not refunded on refunded charges (US) — a
full refund still leaves the fee as a loss; flag as fee leak, not mismatch.

## PayPal — commercial transactions (US)
Platform: paypal. Rule: 3.49% + fixed fee ($0.49 USD) for standard
commercial transactions. Verify: paypal.com/us/legalhub.
Reconciliation note: fixed fee is per transaction in the currency received;
multi-currency exports need per-currency mapping memories.

## Refunds — cross-platform
Rule: refunded orders rarely net to zero: listing/processing/fixed fees are
usually kept by the platform. Expected net for a full refund is negative
(the kept fees). Reconciliation note: treat "refund = gross, net = −fees"
as correct; flag only when net ≠ gross − fees − refund.

## Duplicates — cross-platform
Rule: settlement exports re-issue corrected rows; the same order id can
appear twice with identical or amended amounts. Reconciliation note:
identical duplicates are dropped and traced; amended duplicates (same id,
different amounts) become exception cases for human review, never silently
summed.

## Currency — cross-platform
Rule: never sum across currencies. One datapack per seller, one ledger per
currency; conversion happens only in the explain step with the rate and
date recorded in the decision trace.
