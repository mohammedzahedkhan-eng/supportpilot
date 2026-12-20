"""AI classification: label every ticket with a category, sentiment and urgency.

For each ticket that has no labels yet, we:
  1. Redact personal data (privacy requirement from docs/REQUIREMENTS.md)
  2. Send ONLY the subject and body to Claude (never the customer's email)
  3. Get back structured, validated labels
  4. Save them in the tickets table

Two engines:
  --engine rules   free keyword rules (see rules.py), the default
  --engine claude  Claude AI: understands meaning, costs a little per ticket

Run it with:  uv run python -m supportpilot.classify --limit 20
         or:  uv run python -m supportpilot.classify --engine claude --limit 20
"""

import argparse
import re
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import anthropic
from pydantic import BaseModel

from supportpilot.db import connect, create_schema
# The answer's shape (category, sentiment, urgency, reason) lives in
# labels.py, so the AI engine and the free rule engine share it.
from supportpilot.labels import TicketLabels
from supportpilot.rules import label_with_rules

MODEL = "claude-opus-5-5"

# Prices in US dollars per 1 million tokens (see Anthropic's pricing page).
# A token is roughly 3/4 of a word. We use these to report what a run cost.
PRICE_PER_MILLION_INPUT = 4.00
PRICE_PER_MILLION_OUTPUT = 20.00

# ---------------------------------------------------------------------------
# 1. The shape of the answer: TicketLabels, imported from labels.py above.
#    The SDK turns it into a JSON schema, Claude's reply is constrained to
#    match it ("structured output"), and the SDK checks the reply against it.
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 2. The instructions (the "system prompt").
#
# Good prompts give the model the same context you'd give a new teammate:
# who the business is, what each label means, and the client's own rules.
# The urgency rules come straight from Dana's definition in the requirements.
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = """\
You label customer support emails for Brew & Bean, an online coffee \
subscription company. Read the email and choose labels.

Categories:
- shipping: late, lost, damaged or misdelivered orders
- billing: charges, double charges, refunds, wrong prices
- subscription: pausing, skipping, changing address or plan
- product_quality: taste, freshness, wrong item or roast
- account: login, password, website problems
- cancellation: the customer wants to cancel or threatens to
- health_safety: allergic reactions, illness, anything about health
- other: anything that fits none of the above

Sentiment: positive, neutral, negative, or angry.

Urgency (the client's own definition):
- urgent: double charges, missing refunds, any health or safety issue, \
or a customer threatening to cancel
- normal: a real problem that needs a reply
- low: simple questions and requests

Personal details in the email have been replaced with tags like [EMAIL]. \
Keep the reason to one short sentence.
"""

# ---------------------------------------------------------------------------
# 3. Privacy: redact personal data before it leaves our system.
#
# This is "data minimization": send only what the AI needs to do the job.
# Regex redaction catches common patterns; it isn't perfect, which is one
# reason the requirements doc lists legal sign-off as an open question.
# ---------------------------------------------------------------------------
REDACTIONS = [
    # someone@example.com
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"),
    # Phone numbers like (555) 123-4567 or 555-123-4567
    (re.compile(r"\(?\b\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}\b"), "[PHONE]"),
    # Card numbers: 13-16 digits, possibly in groups
    (re.compile(r"\b(?:\d[ -]?){13,16}\b"), "[CARD]"),
    # Street addresses ending in a US state + ZIP code, e.g. "12 Oak St, Springfield, IL 62701"
    # (periods are allowed inside, because of "Apt. 5" or "St.")
    (re.compile(r"\b\d{1,6}\s[^!?\n]*?\b[A-Z]{2}\s\d{5}\b"), "[ADDRESS]"),
    # Military addresses, e.g. "PSC 1234, Box 5678, APO AA 12345"
    (re.compile(r"\b(?:PSC|Unit|USNS|USNV|USS|USCGC)\b[^!?\n]*?\b(?:APO|FPO|DPO)\s[A-Z]{2}\s\d{5}\b"), "[ADDRESS]"),
]


def redact(text: str) -> str:
    """Replace personal data in text with placeholder tags."""
    for pattern, tag in REDACTIONS:
        text = pattern.sub(tag, text)
    return text


# ---------------------------------------------------------------------------
# 4. Call Claude for one ticket.
# ---------------------------------------------------------------------------
class ClassificationResult(BaseModel):
    ticket_id: str
    labels: TicketLabels | None  # None if no valid labels came back
    stop_reason: str | None
    input_tokens: int
    output_tokens: int


def classify_ticket(client: anthropic.Anthropic, ticket_id: str, subject: str, body: str) -> ClassificationResult:
    email_text = redact(f"Subject: {subject}\n\n{body}")

    response = client.beta.messages.parse(
        model=MODEL,
        # Upper limit on the reply length, including the model's thinking.
        max_tokens=2048,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": email_text}],
        # output_format makes the reply match TicketLabels exactly.
        output_format=TicketLabels,
        # Effort controls how hard the model thinks. Labeling a short email
        # is easy, so "low" saves time and money.
        output_config={"effort": "low"},
        # If a safety check declines a request, retry on a suitable fallback
        # model instead of failing ("default" lets Anthropic pick it).
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )

    labels = None
    # Always check WHY the model stopped before trusting the content.
    if response.stop_reason != "refusal":
        labels = response.parsed_output

    return ClassificationResult(
        ticket_id=ticket_id,
        labels=labels,
        stop_reason=response.stop_reason,
        input_tokens=response.usage.input_tokens,
        output_tokens=response.usage.output_tokens,
    )


# ---------------------------------------------------------------------------
# 5. Read unlabeled tickets and save results.
# ---------------------------------------------------------------------------
def unlabeled_tickets(conn: sqlite3.Connection, limit: int) -> list[tuple[str, str, str]]:
    """The newest tickets that don't have labels yet (newest = most useful first)."""
    return conn.execute(
        """
        SELECT ticket_id, subject, body
        FROM tickets
        WHERE category IS NULL
        ORDER BY created_at DESC
        LIMIT ?
        """,
        (limit,),
    ).fetchall()


def save_labels(conn: sqlite3.Connection, result: ClassificationResult) -> None:
    with conn:  # transaction: commit this update
        conn.execute(
            "UPDATE tickets SET category = ?, sentiment = ?, urgency = ? WHERE ticket_id = ?",
            (result.labels.category, result.labels.sentiment, result.labels.urgency, result.ticket_id),
        )


def run_rules(conn: sqlite3.Connection, tickets: list[tuple[str, str, str]]) -> None:
    """Label tickets with the free keyword rules (see rules.py)."""
    print(f"Labeling {len(tickets):,} tickets with keyword rules (free)...")
    counts: dict[str, int] = {}
    for ticket_id, subject, body in tickets:
        labels = label_with_rules(subject, body)
        save_labels(conn, ClassificationResult(
            ticket_id=ticket_id, labels=labels, stop_reason=None,
            input_tokens=0, output_tokens=0,
        ))
        counts[labels.category] = counts.get(labels.category, 0) + 1

    # Show a quick summary, biggest category first.
    for category, n in sorted(counts.items(), key=lambda item: -item[1]):
        print(f"  {category:<16} {n:,}")
    print("Cost: $0.00")


def main() -> None:
    # argparse reads options from the command line, e.g. --limit 20.
    parser = argparse.ArgumentParser(description="Label support tickets.")
    parser.add_argument("--engine", choices=["rules", "claude"], default="rules",
                        help="rules = free keyword matching (default); claude = AI (needs API credit).")
    parser.add_argument("--limit", type=int, default=20,
                        help="How many unlabeled tickets to classify (default: 20).")
    parser.add_argument("--workers", type=int, default=5,
                        help="Claude only: requests sent at the same time (default: 5).")
    args = parser.parse_args()

    conn = connect()
    create_schema(conn)
    tickets = unlabeled_tickets(conn, args.limit)
    if not tickets:
        print("Every ticket is already labeled.")
        return

    if args.engine == "rules":
        run_rules(conn, tickets)
        conn.close()
        return

    # The client finds your credentials automatically (from `ant auth login`
    # or the ANTHROPIC_API_KEY environment variable). Never write a key in code.
    client = anthropic.Anthropic()
    print(f"Classifying {len(tickets)} tickets with {MODEL}...")
    try:
        run_claude(conn, client, tickets, args.workers)
    # Turn common API errors into one clear sentence instead of a long traceback.
    except anthropic.BadRequestError as error:
        if "credit balance" in str(error):
            print("Error: your Anthropic credit balance is too low. Add credit at "
                  "https://platform.claude.com/buy_credits or use --engine rules (free).")
        else:
            print(f"Error: the API rejected the request: {error.message}")
    except anthropic.AuthenticationError:
        print("Error: not signed in. Run `ant auth login` or set ANTHROPIC_API_KEY.")
    except anthropic.APIConnectionError:
        print("Error: could not reach the Anthropic API. Check your internet connection.")
    finally:
        conn.close()  # "finally" runs whether or not an error happened


def run_claude(conn: sqlite3.Connection, client: anthropic.Anthropic,
               tickets: list[tuple[str, str, str]], workers: int) -> None:
    """Label tickets with Claude, several at a time, and report the cost."""

    # ThreadPoolExecutor runs several API calls at once. Each call mostly
    # waits on the network, so doing 5 at a time is about 5x faster.
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(classify_ticket, client, *ticket) for ticket in tickets]

        total_in = total_out = unlabeled = 0
        for future in futures:
            result = future.result()
            total_in += result.input_tokens
            total_out += result.output_tokens
            if result.labels is None:
                unlabeled += 1
                print(f"  {result.ticket_id}: no labels (stop reason: {result.stop_reason}), "
                      "left for the next run")
                continue
            save_labels(conn, result)
            labels = result.labels
            print(f"  {result.ticket_id}: {labels.category:<16} {labels.sentiment:<8} "
                  f"{labels.urgency:<7} {labels.reason}")

    # Show what this run cost, and what labeling everything would cost.
    cost = total_in / 1e6 * PRICE_PER_MILLION_INPUT + total_out / 1e6 * PRICE_PER_MILLION_OUTPUT
    per_ticket = cost / len(tickets)
    print(f"\nTokens: {total_in:,} in, {total_out:,} out. Left unlabeled: {unlabeled}")
    print(f"Cost of this run: ${cost:.4f} (about ${per_ticket:.4f} per ticket)")
    print(f"Estimate for 2,000 tickets/month: ${per_ticket * 2000:.2f}")


if __name__ == "__main__":
    main()
