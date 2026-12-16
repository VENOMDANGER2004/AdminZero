"""Agent registry: what the hub offers and which job each agent takes off the team."""

AGENTS = [
    {
        "id": "workflow-miner",
        "name": "Workflow Miner",
        "status": "planned",
        "summary": "Clusters a team's task log and ranks the repetitive workflows most worth automating.",
        "replaces": "Guessing which manual process to automate first",
    },
    {
        "id": "campaign-qc",
        "name": "Campaign QC Agent",
        "status": "live",
        "summary": "Checks campaign copy against the offer: discount math, dates, promo codes, links, "
        "SMS length and compliance, then suggests corrected copy.",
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
        "status": "planned",
        "summary": "Flags merchants who have not adopted a feature and drafts follow-ups for human approval.",
        "replaces": "Tracking adoption in spreadsheets and writing follow-ups by hand",
    },
    {
        "id": "win-back-agent",
        "name": "Win-back Agent",
        "status": "planned",
        "summary": "Scores churn risk with XGBoost, explains it with SHAP and drafts retention actions.",
        "replaces": "Noticing at-risk merchants too late",
    },
    {
        "id": "onboarding-agent",
        "name": "Onboarding Document Agent",
        "status": "planned",
        "summary": "Extracts merchant details from menus, price lists and invoices into the CRM.",
        "replaces": "Manual data entry during merchant onboarding",
    },
    {
        "id": "support-copilot",
        "name": "Support Copilot",
        "status": "planned",
        "summary": "Answers routine merchant questions with RAG over policy docs and escalates the rest.",
        "replaces": "Answering the same merchant questions every day",
    },
]
