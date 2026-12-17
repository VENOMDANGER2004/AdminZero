"""Agent registry: what the hub offers and which job each agent takes off the team."""

AGENTS = [
    {
        "id": "workflow-miner",
        "name": "Workflow Miner",
        "status": "live",
        "summary": "Clusters a team's task log into repeated task patterns and ranks the hours each agent "
        "could take over.",
        "replaces": "Guessing which manual process to automate first",
    },
    {
        "id": "campaign-qc",
        "name": "Campaign QC Agent",
        "status": "live",
        "summary": "Checks campaign copy and banner images against the offer: discount math, dates, promo codes, "
        "links, SMS length and compliance, then suggests corrected copy.",
        "replaces": "Manual line-by-line review of every merchant campaign",
    },
    {
        "id": "report-agent",
        "name": "Report Agent",
        "status": "live",
        "summary": "Answers plain-English questions about merchant data with guarded, read-only SQL and builds "
        "the weekly merchant report for scheduled email.",
        "replaces": "Pulling and formatting weekly merchant reports",
    },
    {
        "id": "follow-up-agent",
        "name": "Adoption & Follow-up Agent",
        "status": "live",
        "summary": "Finds merchants who are not using features in their plan and drafts checked follow-ups "
        "for a person to approve.",
        "replaces": "Tracking adoption in spreadsheets and writing follow-ups by hand",
    },
    {
        "id": "win-back-agent",
        "name": "Win-back Agent",
        "status": "live",
        "summary": "Scores churn risk with a logistic-regression model tested on later dates, explains each "
        "score and drafts a retention plan.",
        "replaces": "Noticing at-risk merchants too late",
    },
    {
        "id": "onboarding-agent",
        "name": "Onboarding Document Agent",
        "status": "live",
        "summary": "Reads signup forms and menus with a vision LLM, then checks GSTIN, PIN code, FSSAI, prices "
        "and duplicates before the record is queued.",
        "replaces": "Manual data entry during merchant onboarding",
    },
    {
        "id": "support-copilot",
        "name": "Support Copilot",
        "status": "live",
        "summary": "Answers merchant questions from policy documents with citations, and hands risky or "
        "account-specific ones to the right team.",
        "replaces": "Answering the same merchant questions every day",
    },
]
