import { Link } from "react-router-dom";
import { AGENTS } from "../agents.js";
import SplitText from "../components/reactbits/SplitText.jsx";

// Step-by-step guide for every agent. Screenshots live in public/guide/ (604 × 508, cropped to the page area, taken from the running
// site with the sample data and a real LLM). Every merchant, person and number in them is fictional.
const STEPS = {
  "workflow-miner": [
    {
      title: "Pick the sample log or bring your own",
      text: "The sample log has 353 fictional tasks from a six-person ops team over four weeks. To use your own, open “My own CSV” and paste or upload a file with the columns date, person, task and minutes (up to 300 KB). Leave “Name the patterns with the LLM” on for readable names, then select Mine the log.",
      img: "workflow-miner-1",
      alt: "The task log form with the sample log selected, the LLM toggle on and the Mine the log button",
    },
    {
      title: "Read the summary and the task field",
      text: "The figures at the top show the hours logged each week and how many an agent could take over. Below them, each dot is one task: orange dots are work an agent can take, blue ones a self-serve form would handle, and grey ones stay with people. Hover over a dot (or tap it on a phone) to see its pattern.",
      img: "workflow-miner-2",
      alt: "Four summary figures above a field of dots grouped by agent, with a legend",
    },
    {
      title: "Start with the longest bar",
      text: "“Where the hours go” ranks each agent by the hours a week it would save. Select an agent's name to open it. The patterns table further down lists every pattern with example tasks.",
      img: "workflow-miner-3",
      alt: "Bars ranking the hours per week each agent could take over",
    },
  ],
  "campaign-qc": [
    {
      title: "Load an example or paste your campaign",
      text: "Choose the channel, paste the message, and fill in the offer settings: discount, prices, promo code, dates and link. The settings are the source of truth, and the copy is checked against them.",
      img: "campaign-qc-1",
      alt: "The campaign form filled with the Broken SMS blast example",
    },
    {
      title: "Run QC and read the verdict",
      text: "Blocked means at least one rule failed. In this example the copy says 30% off when the offer is 25%, the final price is wrong, {name} was never filled in and the end date does not match. Every failed check says what to change.",
      img: "campaign-qc-2",
      alt: "A Blocked verdict with a score of 0 and the failed checks listed",
    },
    {
      title: "Use the suggested copy",
      text: "With the LLM on, it reviews the tone and writes corrected copy. “Use this copy” puts it in the message box. Run QC again: the new copy goes through the same rules.",
      img: "campaign-qc-3",
      alt: "The LLM review and its suggested corrected SMS",
    },
    {
      title: "Check a banner image",
      text: "Open the Banner image tab, then pick a sample or upload a PNG or JPG. The vision LLM reads the text on the banner, and the same rules check it against the offer. Without an LLM you can type the banner text instead.",
      img: "campaign-qc-4",
      alt: "The broken banner sample, the text the vision LLM read from it and a Blocked verdict",
    },
  ],
  "report-agent": [
    {
      title: "Ask a question or pick a saved report",
      text: "Type a question in plain English, for example “Which 5 cities had the highest GMV in the last 30 days?”. The saved reports underneath run fixed, tested queries and need no LLM.",
      img: "report-agent-1",
      alt: "The question box with a question typed in and the saved report buttons",
    },
    {
      title: "Read the answer, the chart and the SQL",
      text: "The badge says where the answer came from: a saved report or SQL written by the LLM. Before LLM-written SQL runs, it is checked: one read-only SELECT, the two report tables only, a time limit and a row cap. Open “Show the SQL” to read it, or download the rows as CSV.",
      img: "report-agent-2",
      alt: "Top 5 cities by GMV as a short answer, a bar chart and a table",
    },
    {
      title: "Preview the weekly email",
      text: "Every Monday, n8n fetches this report and emails it. “Preview this week's email” shows exactly what would be sent. No LLM is involved, so every number comes from the saved reports.",
      img: "report-agent-3",
      alt: "The weekly merchant report email preview with a week-at-a-glance table",
    },
  ],
  "follow-up-agent": [
    {
      title: "See which features go unused",
      text: "The bars show, for each feature, how many merchants whose plan includes it have switched it on. Pick a feature, filter by account manager, city or plan if you like, choose WhatsApp or email and how many merchants, then select Find merchants and draft.",
      img: "follow-up-1",
      alt: "Feature adoption bars above the form for finding merchants and drafting follow-ups",
    },
    {
      title: "Review each draft",
      text: "The agent finds active merchants who pay for the feature but have not turned it on, and the LLM writes one message for each. Rules check every draft: it names the feature, invents no offers or prices, avoids pressure, greets the owner, says it is from AdminZero, is signed by the account manager and fits the channel. You can edit the text.",
      img: "follow-up-2",
      alt: "A WhatsApp draft for a grocery store with Approve and Reject buttons and its checks",
    },
    {
      title: "Approve or reject",
      text: "Approved messages wait in the Outbox. This demo sends nothing; in real use, the outbox would feed WhatsApp or email.",
      img: "follow-up-3",
      alt: "The Outbox with one approved, queued WhatsApp message",
    },
  ],
  "win-back-agent": [
    {
      title: "See who is most likely to drop",
      text: "A logistic-regression model scores every merchant on one question: will GMV over the next 28 days fall below 60% of the last 28? The figures at the top show how well it did on weeks it never saw (AUC 0.95). Use the tabs to switch between high, medium and low risk, then select a merchant.",
      img: "win-back-1",
      alt: "Model figures above a list of high-risk merchants with their GMV change",
    },
    {
      title: "See why",
      text: "The factors come from the model itself: what pushed this merchant's score up or down, for example “No orders on 9 of the last 14 days”.",
      img: "win-back-2",
      alt: "One merchant's risk score with bars for the factors that raised it",
    },
    {
      title: "Draft the plan",
      text: "Select “Draft a win-back plan”. The LLM picks actions from a fixed playbook and writes call notes and a WhatsApp check-in. Rules make sure the message has no offers, no pressure and no mention of risk scores. The account manager decides whether to call.",
      img: "win-back-3",
      alt: "Playbook actions, call notes and a WhatsApp check-in message with passed checks",
    },
  ],
  "onboarding-agent": [
    {
      title: "Pick a sign-up form or upload a photo",
      text: "There are three sample forms: a clean one, one with mistakes, and one for a merchant who is already signed up. You can also upload a photo of a filled-in paper form.",
      img: "onboarding-1",
      alt: "Three sample sign-up forms and an upload box",
    },
    {
      title: "Read and check",
      text: "The vision LLM reads the form into fields, and you can correct any of them. Rules then check each detail.",
      img: "onboarding-2",
      alt: "Fields read from the form, under a Needs fixes verdict",
    },
    {
      title: "Fix what the rules found",
      text: "This form has a 9-digit phone number, an incomplete email address, a Gujarat PIN code for a Mumbai cafe, and a GSTIN with the wrong state and checksum. Each check says what to do.",
      img: "onboarding-3",
      alt: "Failed checks for phone number, email, PIN code and GSTIN",
    },
    {
      title: "Submit for account setup",
      text: "When every check passes, Submit queues the merchant for setup. Submitting runs the checks again, so a form that still has failed checks is blocked.",
      img: "onboarding-4",
      alt: "All checks passed and a message saying the merchant is queued for account setup",
    },
  ],
  "support-copilot": [
    {
      title: "Ask as a merchant would",
      text: "Type a question or pick one of the examples.",
      img: "support-copilot-1",
      alt: "The question box with example questions underneath",
    },
    {
      title: "Get an answer with sources",
      text: "The copilot searches seven policy documents for the closest sections, and the LLM answers from those sections only. If the answer cites a section it was not given, or uses a number that is not in the policy, the policy text is shown instead.",
      img: "support-copilot-2",
      alt: "An Answered verdict, a one-line answer and the policy sections it came from",
    },
    {
      title: "Some questions go to a person",
      text: "Questions about fraud, legal action, data deletion, a specific payout or a fee waiver are handed to the right team with a priority. The merchant gets a holding reply straight away.",
      img: "support-copilot-3",
      alt: "A question handed to Risk & Security with high priority and the holding reply",
    },
  ],
};

const CONSOLE_STEPS = [
  {
    title: "Every run in one place",
    text: "Runs, LLM calls, tokens and errors across all agents, then each agent's success rate and average time. “Degraded” means the agent fell back to rules because the LLM failed or was turned off.",
    img: "console-1",
    alt: "Run totals and a table of runs by agent",
  },
  {
    title: "What each agent decided",
    text: "Outcomes show what happened on each run, such as blocked or approved, or answered or handed off. The recent runs table below lists every run with its time and input.",
    img: "console-2",
    alt: "Outcome bars for each of the seven agents",
  },
];

function Step({ n, step }) {
  return (
    <li className="guide-step">
      <div>
        <span className="step-n">Step {n}</span>
        <h3>{step.title}</h3>
        <p>{step.text}</p>
      </div>
      <figure>
        <a href={`/guide/${step.img}.jpg`} target="_blank" rel="noreferrer" aria-label={`Open the screenshot full size: ${step.alt}`}>
          <img src={`/guide/${step.img}.jpg`} alt={step.alt} width="604" height="508" loading="lazy" decoding="async" />
        </a>
        <figcaption>{step.alt}.</figcaption>
      </figure>
    </li>
  );
}

export default function Guide() {
  return (
    <div className="page guide">
      <header className="page-head">
        <span className="kicker">Guide</span>
        <SplitText
          tag="h1"
          text="How to use each agent"
          className="page-title"
          splitType="words"
          from={{ opacity: 0, y: 24 }}
          to={{ opacity: 1, y: 0 }}
          duration={0.6}
          delay={70}
          textAlign="left"
          trigger="load"
        />
        <p className="lead">
          Every agent works the same way: you give it something, rules check the facts, the LLM helps with the
          wording, and a person makes the call. Each step below shows the real screen.
        </p>
      </header>

      <section className="guide-before">
        <div className="section-title"><h2>Before you start</h2></div>
        <ul>
          <li><strong>The data is made up.</strong> Every merchant, person, phone number and rupee on this site is fictional, so try anything.</li>
          <li><strong>The LLM switch.</strong> Each agent has one. Off, it runs on rules and templates alone; on, it writes and reads with an LLM, and the rules still check the result.</li>
          <li><strong>Nothing is sent.</strong> Approved messages wait in an outbox and new merchants in a queue. No email, SMS or account is created.</li>
          <li><strong>The first click can be slow.</strong> The server sleeps when nobody is using it and takes a few seconds to wake up.</li>
        </ul>
      </section>

      <ol className="guide-toc" aria-label="Agents in this guide">
        {AGENTS.map((a) => (
          <li key={a.id}>
            <a href={`#${a.id}`}><span className="n">{a.n}</span>{a.name}</a>
          </li>
        ))}
        <li>
          <a href="#console"><span className="n">–</span>Agent Console</a>
        </li>
      </ol>

      {AGENTS.map((a) => (
        <section key={a.id} id={a.id} className="guide-agent" aria-labelledby={`${a.id}-h`}>
          <header>
            <span className="n">{a.n}</span>
            <h2 id={`${a.id}-h`}>{a.name}</h2>
            <Link className="btn btn-sm btn-outline" to={`/agents/${a.id}`}>Open the agent</Link>
          </header>
          <p className="guide-summary">{a.summary}</p>
          <ol className="guide-steps">
            {(STEPS[a.id] || []).map((s, i) => <Step key={s.img} n={i + 1} step={s} />)}
          </ol>
        </section>
      ))}

      <section id="console" className="guide-agent" aria-labelledby="console-h">
        <header>
          <span className="n">–</span>
          <h2 id="console-h">Agent Console</h2>
          <Link className="btn btn-sm btn-outline" to="/console">Open the console</Link>
        </header>
        <p className="guide-summary">Every agent run is logged: when it ran, what it decided, whether the LLM was used and how many tokens it took.</p>
        <ol className="guide-steps">
          {CONSOLE_STEPS.map((s, i) => <Step key={s.img} n={i + 1} step={s} />)}
        </ol>
      </section>

      <section className="guide-before">
        <div className="section-title"><h2>Run it on your own computer</h2></div>
        <p>
          The README on <a href="https://github.com/VENOMDANGER2004/AdminZero" target="_blank" rel="noreferrer">GitHub</a> has the
          setup steps: a Python backend, a React frontend, and an optional LLM key. Without a key, every agent still works on its rules.
        </p>
      </section>
    </div>
  );
}
