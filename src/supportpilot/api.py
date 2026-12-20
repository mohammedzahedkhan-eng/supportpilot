"""SupportPilot web API: the support report, served over HTTP.

Until now, only someone with Python and this project could see the report.
An API (Application Programming Interface) puts each part of the report
behind a web address ("endpoint"), e.g. http://127.0.0.1:8000/overdue.
Anything that speaks HTTP can then use it: a browser, a dashboard (Step 9),
Slack, or the client's own software. That's how an FDE plugs a tool into a
customer's world.

The answers come back as JSON: plain text that every programming language
can read, like a list of Python dictionaries.

We don't write any new SQL here. Every endpoint reuses a function from
queries.py. The API is just a new "front door" onto the same logic.

Run it with:   uv run fastapi dev src/supportpilot/api.py
Then open:     http://127.0.0.1:8000/docs   (interactive docs, made for free)
"""

import json
import sqlite3
from collections.abc import Iterator
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Query

from supportpilot import queries
from supportpilot.db import connect

# The app object. FastAPI uses the title and description on the /docs page.
app = FastAPI(
    title="SupportPilot API",
    description="Support ticket insights for Brew & Bean.",
    version="0.1.0",
)


# ---------------------------------------------------------------------------
# A database connection for each request.
#
# FastAPI can serve several requests at the same time, on different threads.
# A SQLite connection shouldn't be shared between threads, so every request
# opens its own connection and closes it when the request is finished.
#
# "Depends" is FastAPI's dependency injection: an endpoint that asks for
# `conn: Db` gets a fresh connection from this function automatically.
# `yield` hands the connection over; the code after it runs once the
# response is sent ("finally" makes sure it runs even after an error).
# ---------------------------------------------------------------------------
def get_db() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


# Annotated lets us name "a connection that comes from get_db" once and reuse it.
Db = Annotated[sqlite3.Connection, Depends(get_db)]


def to_records(df) -> list[dict[str, Any]]:
    """Turn a pandas table into a list of dicts that can be sent as JSON.

    pandas uses its own number types (like numpy.int64) that the JSON
    encoder doesn't know. Going through pandas' own to_json() converts
    everything to plain numbers and text first.
    """
    return json.loads(df.to_json(orient="records"))


# ---------------------------------------------------------------------------
# Endpoints.
#
# @app.get("/path") means: when someone sends a GET request (what a browser
# does when you open a link) to this path, run this function and send back
# what it returns, as JSON.
#
# The docstring of each function becomes its description on /docs.
# ---------------------------------------------------------------------------
@app.get("/")
def health() -> dict[str, str]:
    """Health check: answers instantly if the server is running.

    Cloud platforms (Step 12) call this regularly to check the app is alive.
    """
    return {"status": "ok", "service": "supportpilot"}


@app.get("/summary")
def summary(conn: Db) -> dict[str, Any]:
    """Headline numbers: tickets by status, and how many are overdue."""
    statuses = queries.status_summary(conn)
    return {
        "as_of": queries.AS_OF,
        # dict(zip(...)) turns two columns into {"closed": 8181, "open": 524, ...}
        "tickets_by_status": dict(zip(statuses["status"], statuses["tickets"].astype(int))),
        "overdue": len(queries.overdue_tickets(conn)),
    }


@app.get("/weekly-volume")
def weekly_volume(conn: Db) -> list[dict[str, Any]]:
    """How many tickets arrived each week."""
    return to_records(queries.weekly_volume(conn))


@app.get("/overdue")
def overdue(
    conn: Db,
    # Query(...) declares a URL parameter, e.g. /overdue?limit=5.
    # ge/le ("greater or equal" / "less or equal") reject silly values:
    # /overdue?limit=0 gets an automatic "422 Unprocessable" error,
    # without us writing any checking code.
    limit: Annotated[int, Query(ge=1, le=1000, description="How many tickets to return")] = 50,
) -> dict[str, Any]:
    """Open or pending tickets waiting more than 48 hours, oldest first."""
    df = queries.overdue_tickets(conn)
    return {"total": len(df), "tickets": to_records(df.head(limit))}


@app.get("/urgent")
def urgent(conn: Db) -> list[dict[str, Any]]:
    """Urgent tickets that are still open: what agents should handle first."""
    return to_records(queries.urgent_open_tickets(conn))


@app.get("/categories")
def categories(conn: Db) -> list[dict[str, Any]]:
    """What customers complain about, biggest category first."""
    return to_records(queries.top_categories(conn))


@app.get("/agents")
def agents(conn: Db) -> list[dict[str, Any]]:
    """Each agent's total, closed and still-open tickets."""
    return to_records(queries.agent_workload(conn))


@app.get("/repeat-customers")
def repeat_customers(
    conn: Db,
    min_tickets: Annotated[int, Query(ge=2, le=100)] = 5,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
) -> list[dict[str, Any]]:
    """Customers who keep writing in: likely unhappy, at risk of leaving."""
    return to_records(queries.repeat_customers(conn, min_tickets=min_tickets, limit=limit))
