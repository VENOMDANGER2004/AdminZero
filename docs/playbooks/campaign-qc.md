# Campaign QC Agent: Team Playbook

## What it does

Before a merchant campaign goes out, the agent checks the copy against the offer settings and returns one of three verdicts:

| Verdict | Meaning | What to do |
|---|---|---|
| **Approved** | Every check passed. | Send it. |
| **Needs review** | No blockers, but there are warnings. | Fix the warnings or note why they are fine, then send. |
| **Blocked** | At least one check failed. | Do not send until every failed check is fixed. |

If an LLM key is set, it also reviews the language and writes a corrected version of the copy.

## The workflow it replaces

**Before:** someone reads every campaign line by line, does the discount math by hand, checks the promo code and dates against the offer sheet, counts SMS characters and opens each link.

**After:** paste the campaign and offer settings, select **Run QC**, fix whatever is flagged, and use the suggested copy if it helps. A person still decides whether to send.

## How to use it

1. Open **Campaign QC Agent** on the AdminZero site.
2. Fill in the merchant name, channel and message (and the subject for email).
3. Fill in the **offer settings** exactly as the merchant agreed them. These are the source of truth: the copy is checked against them, never the other way round.
4. Select **Run QC**.
5. Work through the results from the top. Failed checks are listed first.
6. If there is a suggested copy, check it, then select **Use this copy** and run QC again.

## What it checks

| Check | Fails when | Warns when |
|---|---|---|
| Unfilled placeholders | `{name}`, `{{1}}`, `{#var#}`, `[MERCHANT]`, `XXX`, `TBD` left in the copy | |
| Length and channel limits | SMS needs 4+ segments; WhatsApp body over 1,024 characters; email has no subject | SMS needs 2–3 segments; email subject over 60 characters |
| Discount matches offer | Copy says a different % or ₹ amount; discount value missing or impossible | Copy never states the discount; copy advertises a discount when none is set up |
| Price math | Final price does not equal original price minus discount | Copy shows prices but not the final price |
| Offer dates | End date is in the past; start date is after end date; copy shows a different end date | No end date; copy never says when the offer ends; urgency wording does not match the dates |
| Promo code | Code missing from copy, or copy uses a different code | Capitalisation differs; code mentioned but not set up |
| Links | Invalid link or placeholder domain; link does not load (when live checks are on) | `http` instead of `https`; public shortener (in SMS, links must be whitelisted on DLT) |
| Opt-out | Email has no unsubscribe option | SMS or WhatsApp has no opt-out instruction |
| Offer terms | | Offer has no "T&C apply" |
| Claims and tone | | Risky claims ("guaranteed", "you have won"), 3+ words in ALL CAPS, too many exclamation marks |
| Merchant named | | The merchant is not named in the copy |

### Why the ₹ sign matters in SMS

One ₹ sign or emoji switches the whole SMS from GSM-7 (160 characters per SMS) to Unicode (70 characters per SMS). A 150-character message with a ₹ sign is billed as 3 SMS. The agent flags this and suggests writing "Rs." instead.

## Score

The score starts at 100 and loses 25 points for each failed check and 8 for each warning. It is a quick signal; the verdict is what decides whether to send.

## How it works

The agent is a LangGraph graph with three steps:

1. **Run checks:** each check above is a deterministic Python function. Facts like math, dates and codes are never left to the LLM.
2. **LLM review** (optional): the model gets the offer settings and the failed checks and returns a summary, extra issues and corrected copy. It is told to use only the facts in the offer settings.
3. **Score:** the verdict is computed from the checks.

If the LLM is not configured, rate-limited or fails, the agent still returns the rule results, and the run is logged as `degraded` in the Agent Console.

If the offer's own prices do not match its discount (the price math check fails), the prices are left out of what the LLM sees, and it is told not to put any price in the corrected copy. Otherwise it would repeat the wrong price. Fix the prices in the offer settings first.

**Tested with a real LLM** (Gemini `gemini-2.5-flash`, `LLM_REASONING_EFFORT=low`, 17 Dec 2026): each review took about 3 seconds. Both corrected copies were then run back through the rule checks:
- **Clean WhatsApp offer:** passes all 11 checks.
- **Broken SMS blast:** fixes every problem in the copy. The one failure left is the offer's price math, which only a person can fix.

This test found two problems, both now fixed. The LLM repeated the broken example's wrong price (Rs. 1600). It also wrote "25 percent", which the discount check did not recognise until then.

## Adding a new rule

1. Write a function in `backend/app/agents/campaign_qc/rules.py` that takes `(campaign, today)` and yields `CheckResult` objects.
2. Add it to `ALL_CHECKS` in the same file.
3. Add a test in `backend/tests/test_campaign_rules.py` and run `pytest`.

## Known limits

- Dates in the copy are read in Indian day-month order (25/12/2026, 25 Dec, Dec 25).
- It reads text only. Banner images are not checked yet (planned: vision model).
- DLT template matching is not checked; the agent only flags links and characters that commonly cause DLT problems.
