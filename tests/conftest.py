"""Shared test setup ("fixtures") for every test file in this folder.

pytest finds this file automatically. A fixture is a function marked with
@pytest.fixture; any test that names it as a parameter gets its result.
pytest runs the fixture before the test, and the code after `yield`
afterwards, to clean up.

The big idea: tests never touch the real database in data/. Each test gets
a tiny, brand-new database with 4 hand-made tickets, so we know exactly
what every answer should be.
"""

import sqlite3

import pytest
from fastapi.testclient import TestClient

from supportpilot.api import app, get_db
from supportpilot.db import UPSERT_TICKET, create_schema

TEST_KEY = "test-key-123"

# 4 tickets, chosen so each query has a known answer.
# The report's "now" is 2026-11-30 18:00 (queries.AS_OF), so "overdue"
# means created before 2026-11-28 18:00 and still open or pending.
TICKETS = [
    # id,        created_at,            status,    agent,        subject,          category,       sentiment,  urgency
    ("TKT-1", "2026-11-20 10:00:00", "open",    "unassigned", "Charged twice!!", "billing",       "angry",    "urgent"),  # overdue + urgent
    ("TKT-2", "2026-11-30 12:00:00", "open",    "Priya",      "Where is my order?", "shipping",   "negative", "normal"),  # only 6 hours old
    ("TKT-3", "2026-11-01 09:00:00", "closed",  "Tom",        "Burnt beans",     "product_quality", "negative", "normal"),  # old but closed
    ("TKT-4", "2026-11-25 08:00:00", "pending", "Alex",       "Allergic reaction", "health_safety", "negative", "urgent"),  # overdue + urgent
]


@pytest.fixture
def db_path(tmp_path):
    """Create a small test database and return its file path.

    tmp_path is a fixture built into pytest: a fresh empty folder for each
    test, deleted automatically later.
    """
    path = tmp_path / "test.db"
    conn = sqlite3.connect(path)
    create_schema(conn)
    with conn:
        for tid, created, status, agent, subject, category, sentiment, urgency in TICKETS:
            conn.execute(UPSERT_TICKET, {
                "ticket_id": tid, "created_at": created, "date_only": 0,
                "customer_email": "same@example.com", "subject": subject,
                "body": "test body", "status": status, "agent": agent,
            })
            conn.execute(
                "UPDATE tickets SET category = ?, sentiment = ?, urgency = ? WHERE ticket_id = ?",
                (category, sentiment, urgency, tid),
            )
    conn.close()
    return path


@pytest.fixture
def client(db_path, monkeypatch):
    """A fake browser that talks to the API, using the test database.

    - monkeypatch.setenv sets an environment variable for this test only,
      so the API expects TEST_KEY (and the real key in .env is never used).
    - dependency_overrides swaps get_db for our own function: this is the
      payoff of FastAPI's Depends. The endpoints don't change at all; they
      just receive a connection to the test database instead.
    - TestClient sends requests straight to the app, no server needed.
    """
    monkeypatch.setenv("SUPPORTPILOT_API_KEY", TEST_KEY)

    def test_db():
        # check_same_thread=False: TestClient may run the endpoint on another thread.
        conn = sqlite3.connect(db_path, check_same_thread=False)
        try:
            yield conn
        finally:
            conn.close()

    app.dependency_overrides[get_db] = test_db
    yield TestClient(app)
    app.dependency_overrides.clear()  # undo the swap so other tests aren't affected


@pytest.fixture
def auth():
    """The headers a correct caller sends."""
    return {"X-API-Key": TEST_KEY}
