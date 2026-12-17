# Win-back Agent: Team Playbook

## What it does

Scores every merchant on how likely their business is to drop sharply, explains each score, and drafts a retention plan: actions from a fixed playbook, notes for the call and a WhatsApp check-in. The account manager decides what to do.

"Drop" means: **GMV over the next 28 days falls below 60% of the last 28 days.**

| Band | Risk |
|---|---|
| High | 50% or more |
| Medium | 20% to 50% |
| Low | under 20% |

## The workflow it replaces

**Before:** someone notices a merchant has gone quiet weeks after it happened, and the call starts with no context.

**After:** the at-risk list is ready every day, each merchant comes with the reasons, and the call has a plan.

## How to use it

1. Open **Win-back** on the AdminZero site.
2. Check the model figures at the top (test AUC, precision at k). They show how well the model did on weeks it never saw.
3. Use the **High risk / Medium / Low / All** tabs and select a merchant.
4. Read **Why: the biggest factors**. Orange bars raised the risk, blue ones lowered it.
5. Select **Draft a win-back plan**.
6. Read the actions, call notes and message. Copy the message into WhatsApp yourself if you decide to send it.

## The model

A logistic regression, written in plain Python (Newton's method / IRLS, with L2 regularisation). It uses eight signals:

| Signal | What it measures |
|---|---|
| GMV change, last 14 days | Last 14 days compared with the 14 before |
| GMV trend, last 28 days | Slope of daily GMV |
| Days since last order | |
| Days with no orders | In the last 14 days |
| Repeat-customer share | Last 28 days |
| Campaigns sent | Last 28 days |
| Features in use | Out of five |
| Time with us | Years since onboarding |

It is trained on earlier dates and tested on later ones, so the test figures are about predicting the future, not the past. On the fictional data: AUC 0.95; 72% of the top 39 flagged merchants really dropped.

A factor's bar length is its effect on the score (weight × how far the merchant is from average, in log-odds).

## The playbook actions

The LLM may only pick from these, and the rules suggest a default set:

- Account manager call within 48 hours
- Check the store and payment setup
- Help send a re-activation campaign
- Offer to set up the loyalty program
- 20-minute session on unused features

## What the message checks look for

| Check | Fails when | Warns when |
|---|---|---|
| No invented offers or prices | Mentions a price, discount, cashback or free trial | |
| No pressure or false urgency | Pressure words | |
| Does not mention churn scores | Mentions churn, risk scores or "at risk" | |
| Greets the owner by name | | No first name |
| Says it is from AdminZero | | Does not say who is writing |
| Fits WhatsApp | Over 1,024 characters | |

**Tested with a real LLM** (`gemini-2.5-flash`, 17 Dec 2026). The first test found a real problem: the LLM greeted the owner of Kesar Coffee Co as "Kesar" and said it was from "Kesar Coffee Co's account team". Now code puts the owner's real first name in the greeting, the prompt says the account manager works at AdminZero, and a check warns if a message does not say so. The rerun read: "Hi Saumya, this is Rushil from AdminZero."
