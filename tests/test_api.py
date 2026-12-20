"""Tests for the web API: security first, then the answers.

Each test follows the same 3 steps ("Arrange, Act, Assert"):
  1. Arrange: get ready (the fixtures in conftest.py do most of this)
  2. Act:     do one thing, e.g. send one request
  3. Assert:  check the result. `assert x == y` fails the test if it's False.
"""


# --- Security -------------------------------------------------------------

def test_health_is_public(client):
    # The health check needs no key, so cloud platforms can call it.
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_data_needs_a_key(client):
    response = client.get("/summary")  # no X-API-Key header at all
    assert response.status_code == 401


def test_wrong_key_is_refused(client):
    response = client.get("/summary", headers={"X-API-Key": "guess"})
    assert response.status_code == 401


def test_every_data_endpoint_is_protected(client):
    # If someone adds an endpoint and forgets the key, this test catches it.
    for path in ["/summary", "/weekly-volume", "/overdue", "/urgent",
                 "/categories", "/agents", "/repeat-customers"]:
        assert client.get(path).status_code == 401, f"{path} is not protected"


def test_no_key_configured_means_closed(client, monkeypatch):
    # If the server forgot to set a key, it must refuse, not serve everyone.
    monkeypatch.delenv("SUPPORTPILOT_API_KEY")
    response = client.get("/summary", headers={"X-API-Key": ""})
    assert response.status_code == 503


# --- Answers ---------------------------------------------------------------

def test_summary_counts(client, auth):
    body = client.get("/summary", headers=auth).json()
    assert body["tickets_by_status"] == {"open": 2, "closed": 1, "pending": 1}
    assert body["overdue"] == 2  # TKT-1 and TKT-4


def test_overdue_is_oldest_first_and_skips_new_and_closed(client, auth):
    body = client.get("/overdue", headers=auth).json()
    ids = [t["ticket_id"] for t in body["tickets"]]
    assert ids == ["TKT-1", "TKT-4"]  # not TKT-2 (too new) or TKT-3 (closed)


def test_overdue_limit(client, auth):
    body = client.get("/overdue?limit=1", headers=auth).json()
    assert body["total"] == 2           # how many exist...
    assert len(body["tickets"]) == 1    # ...but only 1 sent back


def test_bad_limit_is_rejected(client, auth):
    # Query(ge=1) in api.py rejects 0 with "422 Unprocessable Content".
    assert client.get("/overdue?limit=0", headers=auth).status_code == 422


def test_urgent_includes_open_and_pending_only(client, auth):
    rows = client.get("/urgent", headers=auth).json()
    assert {r["ticket_id"] for r in rows} == {"TKT-1", "TKT-4"}


def test_categories_add_up_to_100_percent(client, auth):
    rows = client.get("/categories", headers=auth).json()
    assert sum(r["tickets"] for r in rows) == 4
    assert round(sum(r["percent"] for r in rows)) == 100


def test_repeat_customers(client, auth):
    rows = client.get("/repeat-customers?min_tickets=4", headers=auth).json()
    # All 4 test tickets came from the same email address.
    assert rows[0]["customer_email"] == "same@example.com"
    assert rows[0]["tickets"] == 4
