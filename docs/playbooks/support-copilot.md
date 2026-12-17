# Support Copilot: Team Playbook

## What it does

Answers routine merchant questions from the company's policy documents and shows where each answer came from. Questions it must not answer go to the right team.

## The workflow it replaces

**Before:** the support team answers "when will I get my money?" twenty times a day, each time searching the policy wiki.

**After:** the copilot answers the routine ones with a citation. People handle the ones that need judgement or access to an account.

## How to use it

1. Open **Support Copilot** on the AdminZero site.
2. Type the merchant's question as they asked it, or pick an example.
3. Select **Ask**.
4. Read the verdict:

| Verdict | Meaning |
|---|---|
| **Answered** | The answer comes from the cited policy sections. |
| **Answered + handed off** | A general answer, and a person also needs to check the merchant's account. |
| **Handed to a person** | The copilot does not answer this one. The hand-off says which team and the priority, plus the holding reply the merchant gets now. |

5. Under **Policy sections found**, check the cited section before you send the answer.

## What goes to a person

| Team | When the question mentions |
|---|---|
| Legal (high priority) | A lawyer, legal notice, court, police, a consumer forum |
| Risk & Security (high priority) | Fraud, hacking, unauthorised access, phishing, "someone logged in / changed / withdrew…", "I never approved…", "without my permission", "it wasn't me" |
| Privacy | Deleting data or closing the account |
| Payments Ops | A specific payout, UTR or transaction that has not arrived |
| Account Manager | A fee waiver or custom pricing |

Questions that no policy covers well (a BM25 score under 3) also go to a person. The copilot never guesses.

## The policy library

Seven fictional documents in `backend/app/agents/support_copilot/policies/`: campaigns, KYC and account, loyalty, online store, payouts, plans and fees, refunds and chargebacks. Each `##` heading is one section. To add or change a policy, edit the Markdown; nothing else is needed.

## How it works

1. **Triage** (rules): the escalation patterns above.
2. **Retrieve:** BM25 search over the policy sections.
3. **Answer** (LLM, optional): a short answer that uses only the sections it was given and cites them by ID. It may not promise refunds, fee waivers or exceptions, and never asks for passwords, OTPs or card numbers.
4. **Check** (rules): if the answer cites a section it was not given, or uses a number that is not in the cited policy, it is replaced with the policy text itself.

With no LLM, the answer is the best-matching policy section, quoted.

**Tested with a real LLM** (`gemini-2.5-flash`, 17 Dec 2026): "Can I send SMS offers at 11 pm?" was answered from the SMS rules (9 am to 9 pm only) with a citation. "Someone logged into my account and changed my bank details" went to Risk & Security with high priority, and the LLM was not asked to answer.
