# Workflow Miner: Team Playbook

## What it does

The Workflow Miner reads a task log (what each person did and how long it took) and answers one question: **which repetitive work should we automate first?**

It groups similar tasks into patterns, matches each pattern to the agent that could take it over, and ranks the agents by the hours per week they would save.

## The workflow it replaces

**Before:** a lead guesses which process to automate, usually the one that annoyed them most recently.

**After:** export a few weeks of task logs, mine them, and start with the longest bar in "Where the hours go".

## How to use it

1. Open **Workflow Miner** on the AdminZero site.
2. Leave **Sample log** selected to try it, or open **My own CSV** and paste or upload your log.
3. Leave **Name the patterns with the LLM** on for readable pattern names.
4. Select **Mine the log**.
5. Read the four figures at the top: hours logged per week, hours an agent could take, number of patterns, and cluster quality.
6. In **A month of tasks, sorted**, hover over a dot (or tap it on a phone) to see its pattern.
7. In **Where the hours go**, select the agent with the most hours to open it.

### The CSV format

```
date,person,task,minutes
2026-11-16,Aarav,Checked Heritage Unisex Salon's email campaign copy before sending,21
```

- `date` in YYYY-MM-DD, `person` as a name or initials, `task` as a short free-text description, `minutes` as a whole number.
- A missing or invalid `minutes` value counts as 15 minutes, and the notes say how many rows were affected.
- Up to 1,500 rows and 300 KB. Hours per week are worked out from the number of ISO weeks the log covers.

## How it works

1. **Parse:** read and clean the CSV.
2. **Cluster:** turn each task into TF-IDF word weights and group similar tasks with agglomerative clustering (average linkage, cosine similarity of at least 0.2). The silhouette score (from −1 to 1) says how clean the groups are; above 0.5 is clear.
3. **Match:** keyword rules map each task to an agent, to "self-serve form" (merchants could update it themselves, no AI needed) or to "keep with people" (meetings, negotiation, training).
4. **Name** (optional): the LLM gives each pattern a short name. It sees only the example tasks, and it never changes hours or matches.
5. **Rank:** add up hours per week for each agent, weighted by how good the fit is.

With no LLM, each pattern is named after its most typical task.

## Limits

- The matching rules use keywords in English. A team that writes tasks differently may get more "Not matched" rows; read their examples and decide.
- Hours come from what people logged. Work nobody logs does not show up.
- The miner suggests; it does not decide. A person picks what to automate next.

**Tested with a real LLM** (`gemini-2.5-flash`, 17 Dec 2026): 353 tasks, 34 patterns, silhouette 0.68, 28.1 of 36.1 hours a week matched to an agent, in about 2 seconds.
