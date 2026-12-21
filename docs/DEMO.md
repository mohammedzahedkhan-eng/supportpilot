# SupportPilot: 3-minute demo script

Use this for a screen-recorded demo (Loom, QuickTime) or live in an interview.
Speak to the **client's problem**, not the tech. The tech comes up only
when it explains a choice.

**Before you start:** run `docker compose up -d`, open http://localhost:8501,
and open the GitHub repo in a second tab.

---

### 0:00 – 0:30 · The problem (no screen yet, or the README)

> "Brew & Bean is a coffee subscription company with four support agents and
> about 2,000 tickets a month. In discovery, the Head of Ops told me three
> things: urgent tickets like double charges and allergic reactions were
> getting buried, nobody knew which complaints were most common, and the weekly
> CEO report took three hours in Excel. So the goal was: nothing waits more
> than 48 hours, and real numbers on what customers complain about."

### 0:30 – 1:30 · The dashboard (the payoff first)

Point at the top four numbers.

> "This is what the team sees each morning. 524 open tickets, and **368 of them
> are overdue**. That's the headline."

Scroll to **Act now: urgent open tickets** and pick `health_safety` in the filter.

> "These are the ones that can't wait: allergic reactions, double charges,
> people about to cancel. 113 are open right now. Agents start here."

Scroll to **Team workload**.

> "This was the surprise: **263 open tickets have no agent at all**. Nobody was
> ever going to answer them. That's a process fix, not a software fix, and
> it's the first thing I'd raise with Dana."

Scroll to **Tickets per week**.

> "Volume doubled from September to November. That's the holiday rush, so
> this will get worse before it gets better."

### 1:30 – 2:30 · How it works (one screen: the README diagram)

> "Under the hood: the helpdesk export is messy (duplicates, three date
> formats, email signatures), so a pandas pipeline cleans it and runs checks.
> It loads into SQLite, and every ticket gets a category, sentiment and
> urgency.
>
> I deliberately started with a **free keyword rules engine**, not an LLM. It
> costs nothing, every label says why, and it gives me a baseline. The
> Claude version is built in, with personal data redacted first, but I'd only
> switch if it clearly beats the rules on a labelled sample.
>
> A FastAPI service sits in front of the data with an API key, and the
> dashboard reads from it."

### 2:30 – 3:00 · Production-readiness (GitHub tab)

Show the green CI badge, then the Actions tab.

> "It runs in Docker with one command. Every push runs 33 tests and a container
> smoke test that checks the API rejects requests without a key. The first CI
> run caught a bad version tag within a minute, which is exactly its job.
>
> Next I'd build the Monday CEO email and fix one known rule gap. That gap is
> already a visible test, so it can't be forgotten."

---

**Tips**

- Practise it out loud three times; aim for 2:45 so you have slack.
- If they interrupt with a question, that's good: answer it, and skip a section.
- Have the terminal ready in case they ask "show me a test": run `uv run pytest -v`.
