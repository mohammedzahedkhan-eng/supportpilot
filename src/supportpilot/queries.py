"""SQL queries that answer the client's questions.

Each function runs one SQL query and returns the result as a pandas
DataFrame (a table). Keeping the queries here, in one place, means the
report below, the API (Step 8) and the dashboard (Step 9) all use the
same tested logic instead of each writing their own.

Run the weekly report with:  uv run python -m supportpilot.queries
"""

import sqlite3

import pandas as pd

from supportpilot.db import connect

# Our data is a snapshot exported at this moment. "Overdue" must be measured
# from the export time, not from today, or every old open ticket would look
# like it's been waiting for weeks.
AS_OF = "2026-11-30 18:00:00"


def run_query(conn: sqlite3.Connection, sql: str, params: dict | None = None) -> pd.DataFrame:
    """Run a SQL query and return the result as a DataFrame."""
    return pd.read_sql_query(sql, conn, params=params)


# ---------------------------------------------------------------------------
# Dana's question: "How busy are we, and is it getting worse?"
# ---------------------------------------------------------------------------
WEEKLY_VOLUME_SQL = """
SELECT
    -- date(x, 'weekday 0', '-6 days') moves a date back to the Monday of
    -- its week, so all tickets from the same week get the same label.
    date(created_at, 'weekday 0', '-6 days') AS week_starting,
    COUNT(*)                                 AS tickets
FROM tickets
GROUP BY week_starting
ORDER BY week_starting
"""


def weekly_volume(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, WEEKLY_VOLUME_SQL)


# ---------------------------------------------------------------------------
# Dana's question: "Which tickets have waited more than 48 hours?"
# This is her success metric: "no ticket waits more than 48 hours".
# ---------------------------------------------------------------------------
OVERDUE_SQL = """
SELECT
    ticket_id,
    created_at,
    -- julianday() turns a date into a number of days; the difference
    -- times 24 is the number of hours the ticket has been waiting.
    CAST((julianday(:as_of) - julianday(created_at)) * 24 AS INTEGER) AS hours_waiting,
    status,
    agent,
    subject,
    customer_email
FROM tickets
WHERE status IN ('open', 'pending')
  AND created_at < datetime(:as_of, '-48 hours')
ORDER BY created_at          -- oldest (most neglected) first
"""


def overdue_tickets(conn: sqlite3.Connection, as_of: str = AS_OF) -> pd.DataFrame:
    # params fills the :as_of placeholder safely (no string gluing).
    return run_query(conn, OVERDUE_SQL, {"as_of": as_of})


# ---------------------------------------------------------------------------
# Dana's question: "Which customers keep writing in?"
# ---------------------------------------------------------------------------
REPEAT_CUSTOMERS_SQL = """
SELECT
    customer_email,
    COUNT(*)        AS tickets,
    MIN(created_at) AS first_ticket,
    MAX(created_at) AS latest_ticket
FROM tickets
GROUP BY customer_email
-- WHERE filters rows BEFORE grouping; HAVING filters groups AFTER counting.
HAVING COUNT(*) >= :min_tickets
ORDER BY tickets DESC, latest_ticket DESC
LIMIT :limit
"""


def repeat_customers(conn: sqlite3.Connection, min_tickets: int = 5, limit: int = 10) -> pd.DataFrame:
    return run_query(conn, REPEAT_CUSTOMERS_SQL, {"min_tickets": min_tickets, "limit": limit})


# ---------------------------------------------------------------------------
# Dana's question: "Is the work spread fairly, and who has a backlog?"
# ---------------------------------------------------------------------------
AGENT_WORKLOAD_SQL = """
SELECT
    agent,
    COUNT(*) AS total_tickets,
    -- In SQLite a comparison gives 1 (true) or 0 (false), so SUM() of a
    -- condition counts the rows where it's true.
    SUM(status = 'closed')             AS closed,
    SUM(status IN ('open', 'pending')) AS still_open
FROM tickets
GROUP BY agent
ORDER BY still_open DESC
"""


def agent_workload(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, AGENT_WORKLOAD_SQL)


# ---------------------------------------------------------------------------
# Dana's #1 question: "What do customers complain about most?"
# Uses the labels added in Step 7 by supportpilot.classify (keyword rules or AI).
# ---------------------------------------------------------------------------
TOP_CATEGORIES_SQL = """
SELECT
    category,
    COUNT(*) AS tickets,
    -- Share of all labeled tickets, as a percentage with 1 decimal place.
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS percent,
    SUM(urgency = 'urgent')                            AS urgent,
    SUM(sentiment IN ('negative', 'angry'))            AS unhappy
FROM tickets
WHERE category IS NOT NULL          -- only tickets that have labels
GROUP BY category
ORDER BY tickets DESC
"""


def top_categories(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, TOP_CATEGORIES_SQL)


# ---------------------------------------------------------------------------
# Agents' question: "What should I handle first?"
# Open urgent tickets, oldest first.
# ---------------------------------------------------------------------------
URGENT_OPEN_SQL = """
SELECT ticket_id, created_at, category, sentiment, agent, subject
FROM tickets
WHERE urgency = 'urgent'
  AND status IN ('open', 'pending')
ORDER BY created_at
"""


def urgent_open_tickets(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, URGENT_OPEN_SQL)


# ---------------------------------------------------------------------------
# Quick headline numbers for the top of the report.
# ---------------------------------------------------------------------------
STATUS_SUMMARY_SQL = """
SELECT status, COUNT(*) AS tickets
FROM tickets
GROUP BY status
ORDER BY tickets DESC
"""


def status_summary(conn: sqlite3.Connection) -> pd.DataFrame:
    return run_query(conn, STATUS_SUMMARY_SQL)


# ---------------------------------------------------------------------------
# The report: a first draft of what Dana spends 3 hours on every Friday.
# ---------------------------------------------------------------------------
def print_section(title: str, df: pd.DataFrame) -> None:
    print()
    print(f"## {title}")
    # index=False hides pandas' row numbers so it reads like a clean table.
    print(df.to_string(index=False))


def main() -> None:
    conn = connect()

    overdue = overdue_tickets(conn)

    print(f"SUPPORT REPORT (data as of {AS_OF})")
    print_section("Tickets by status", status_summary(conn))
    print_section("Weekly volume", weekly_volume(conn))
    print()
    print(f"## Overdue: {len(overdue):,} tickets waiting more than 48 hours")
    print("Oldest 10:")
    print(overdue.head(10)[["ticket_id", "hours_waiting", "agent", "subject"]].to_string(index=False))
    print_section("Agent workload", agent_workload(conn))
    print_section("Customers with 5+ tickets (top 10)", repeat_customers(conn))
    categories = top_categories(conn)
    labeled = int(categories["tickets"].sum()) if not categories.empty else 0
    print()
    print(f"## Top complaint categories ({labeled:,} labeled tickets)")
    if categories.empty:
        print("No labels yet. Run: uv run python -m supportpilot.classify --limit 20")
    else:
        print(categories.to_string(index=False))
        print_section("Urgent tickets still open", urgent_open_tickets(conn))

    conn.close()


if __name__ == "__main__":
    main()
