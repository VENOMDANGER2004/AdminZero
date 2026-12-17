# Adoption & Follow-up Agent: Team Playbook

## What it does

Finds merchants who pay for a feature but have never switched it on, and drafts a short message from their account manager offering to help set it up. **Nothing is sent without a person approving it.**

| Plan | Features included |
|---|---|
| Starter | Loyalty program, feedback forms |
| Growth | + SMS campaigns, WhatsApp campaigns |
| Pro | + online store |

## The workflow it replaces

**Before:** account managers export a feature-adoption sheet, filter it by hand, and write the same nudge message again and again.

**After:** pick a feature, review the drafts, edit if needed, approve. Approved messages wait in the outbox.

## How to use it

1. Open **Adoption & Follow-up** on the AdminZero site. The bars show how many merchants whose plan includes each feature have switched it on.
2. Pick a **feature**. Filter by account manager, city or plan if you like.
3. Choose the **channel** (WhatsApp or email) and **how many** merchants.
4. Select **Find merchants and draft**.
5. Read each draft and its checks. Edit the text if it needs it.
6. Select **Approve** or **Reject**. Approving runs the checks again on your edited text.

## Who is left out, and why

| Skipped | Rule | Why |
|---|---|---|
| New merchants | Joined in the last 14 days | The onboarding team owns them. |
| Inactive merchants | No orders for 14 days | That is a Win-back case, not an adoption one. |
| Declining merchants | GMV in the last 14 days is under 60% of the 14 before | Also a Win-back case. |

The page says how many were skipped for each reason.

## What the checks look for

| Check | Fails when | Warns when |
|---|---|---|
| Mentions the feature | The feature is not named | |
| No invented offers or prices | It mentions a price, discount, %, cashback or free trial | |
| No pressure or false urgency | "Last chance", "hurry", "limited time", "guaranteed" and similar | |
| Greets the owner by name | | It does not open with the owner's first name |
| Says it is from AdminZero | | It does not say who is writing |
| Signed by the account manager | | The account manager's name is missing |
| Fits the channel | Over 1,024 characters (WhatsApp) or 1,500 (email) | |
| Email subject | Missing or over 60 characters | |
| Clear next step | | No question, call or offer to help |

## How it works

1. **Find candidates** (rules): features in the plan that are switched off, minus the merchants above.
2. **Draft** (LLM, optional): one message per merchant from the feature's benefit and setup steps. The LLM never sees owner names or emails; it writes a `{first_name}` placeholder, and code fills in the real name. If the LLM writes a name anyway, code replaces it.
3. **Check** (rules): the table above.

With no LLM, each merchant gets a fixed template that passes every check.

**Tested with a real LLM** (`gemini-2.5-flash`, 17 Dec 2026): three loyalty-program drafts in under 2 seconds, all passing.
