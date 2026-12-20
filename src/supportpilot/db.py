"""Database layer: create the tickets table and load the clean data into it.

This is the "L" (Load) in ETL.

Why a database instead of a CSV file?
  - Many programs can read it at the same time (API, dashboard, reports).
  - It enforces rules: no duplicate IDs, only valid statuses (see SCHEMA).
  - It answers questions fast with SQL, even with millions of rows.
  - It can be updated row by row (Step 7 adds AI labels to each ticket).

We use SQLite: a full SQL database stored in ONE file (data/supportpilot.db).
It's built into Python, so there's nothing to install or run. In Step 12 we
switch to PostgreSQL in the cloud; the SQL you learn here carries over.

Run it with:  uv run python -m supportpilot.db
"""

import sqlite3
from pathlib import Path

import pandas as pd

DB_FILE = Path("data/supportpilot.db")
CLEAN_FILE = Path("data/clean/tickets.csv")

# ---------------------------------------------------------------------------
# The schema: the table's structure and rules.
#
#   TEXT / INTEGER    the column's data type
#   PRIMARY KEY       unique ID for each row; the database refuses duplicates
#   NOT NULL          the value is required
#   CHECK (...)       the value must satisfy this rule, or the insert fails
#   IF NOT EXISTS     safe to run again: does nothing if it already exists
#
# SQLite has no separate date type. We store dates as ISO 8601 text
# ('2026-09-14 17:46:00'): it sorts correctly as text, and SQLite's date
# functions (date(), datetime(), julianday()) understand it.
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    ticket_id       TEXT PRIMARY KEY,
    created_at      TEXT NOT NULL,
    date_only       INTEGER NOT NULL CHECK (date_only IN (0, 1)),
    customer_email  TEXT NOT NULL,
    subject         TEXT NOT NULL,
    body            TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('open', 'pending', 'closed')),
    agent           TEXT NOT NULL,

    -- Filled in by the AI in Step 7 (empty until then, so no NOT NULL).
    category        TEXT,
    sentiment       TEXT,
    urgency         TEXT
);

-- An index is like the index at the back of a book: it lets the database
-- jump straight to matching rows instead of reading the whole table.
-- We index the columns our queries filter and group by most.
CREATE INDEX IF NOT EXISTS idx_tickets_created_at ON tickets (created_at);
CREATE INDEX IF NOT EXISTS idx_tickets_customer   ON tickets (customer_email);
CREATE INDEX IF NOT EXISTS idx_tickets_status     ON tickets (status);
"""

# ---------------------------------------------------------------------------
# "Upsert" = UPdate or inSERT.
#   - If the ticket_id is new, insert the row.
#   - If it already exists (ON CONFLICT), update it with the new values.
#     "excluded" means "the row we just tried to insert".
#
# This makes loading *idempotent*: running it twice gives the same result
# as running it once. Next week's export can be loaded without creating
# duplicates. Note: the AI columns are NOT overwritten, so re-loading the
# CSV never wipes out labels the AI already added.
#
# The :name placeholders are filled in by sqlite3 from a dictionary.
# Never build SQL by gluing strings together: placeholders protect against
# "SQL injection" (data that sneaks in its own SQL commands).
# ---------------------------------------------------------------------------
UPSERT_TICKET = """
INSERT INTO tickets
    (ticket_id, created_at, date_only, customer_email, subject, body, status, agent)
VALUES
    (:ticket_id, :created_at, :date_only, :customer_email, :subject, :body, :status, :agent)
ON CONFLICT (ticket_id) DO UPDATE SET
    created_at     = excluded.created_at,
    date_only      = excluded.date_only,
    customer_email = excluded.customer_email,
    subject        = excluded.subject,
    body           = excluded.body,
    status         = excluded.status,
    agent          = excluded.agent
"""


def connect(db_file: Path = DB_FILE) -> sqlite3.Connection:
    """Open (or create) the database file and return a connection to it.

    A connection is your "phone line" to the database: every query goes
    through it.
    """
    db_file.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(db_file)


def create_schema(conn: sqlite3.Connection) -> None:
    """Create the table and indexes (safe to run every time)."""
    conn.executescript(SCHEMA)  # executescript runs several SQL statements


def load_tickets(conn: sqlite3.Connection, csv_file: Path = CLEAN_FILE) -> int:
    """Load the clean CSV into the tickets table. Returns the number of rows."""
    df = pd.read_csv(csv_file)

    # SQLite has no True/False type, so store booleans as 1/0.
    df["date_only"] = df["date_only"].astype(int)

    # to_dict("records") turns the table into a list of dictionaries,
    # one per row: [{"ticket_id": "TKT-000001", "status": "closed", ...}, ...]
    rows = df.to_dict(orient="records")

    # "with conn:" wraps everything in a *transaction*: either ALL rows are
    # saved, or (if anything fails) NONE are. No half-loaded tables.
    with conn:
        conn.executemany(UPSERT_TICKET, rows)  # run the upsert once per row
    return len(rows)


def main() -> None:
    conn = connect()
    create_schema(conn)
    loaded = load_tickets(conn)

    # .execute() runs one SQL statement; .fetchone() gets the first result row.
    total = conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
    conn.close()

    print(f"Loaded {loaded:,} rows from {CLEAN_FILE}")
    print(f"The tickets table now holds {total:,} tickets")
    print(f"Database file: {DB_FILE}")


if __name__ == "__main__":
    main()
