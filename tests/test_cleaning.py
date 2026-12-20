"""Tests for the cleaning pipeline (cleaning.py).

These are "unit tests": each checks one small function with a tiny, made-up
input whose correct output we know by heart. If someone later "improves"
a function and breaks it, the test fails and tells them exactly where.
"""

import pandas as pd

from supportpilot.cleaning import (
    fill_missing,
    normalize_emails,
    normalize_status,
    parse_dates,
    remove_duplicates,
    strip_email_noise,
)


def test_remove_duplicates_keeps_first_copy():
    df = pd.DataFrame({"ticket_id": ["A", "A", "B"], "body": ["first", "copy", "other"]})
    result = remove_duplicates(df)
    assert list(result["ticket_id"]) == ["A", "B"]
    assert list(result["body"]) == ["first", "other"]


def test_parse_dates_understands_all_four_formats():
    df = pd.DataFrame({"created_at": [
        "2026-09-14 17:46:00",
        "09/14/2026 05:46 PM",   # US: month first, 12-hour clock
        "14.09.2026 17:46",      # Europe: day first
        "Sep 14, 2026",          # no time at all
    ]})
    result = parse_dates(df)
    # All four mean the same day, so every one must land on 14 September.
    assert (result["created_at"].dt.date == pd.Timestamp("2026-09-14").date()).all()
    # Only the last one has no time, so only it is flagged.
    assert list(result["date_only"]) == [False, False, False, True]


def test_parse_dates_does_not_change_the_input():
    df = pd.DataFrame({"created_at": ["Sep 14, 2026"]})
    parse_dates(df)
    assert df["created_at"][0] == "Sep 14, 2026"  # caller's data untouched


def test_normalize_status():
    df = pd.DataFrame({"status": ["Open", " OPEN ", "closed", "Pending"]})
    assert list(normalize_status(df)["status"]) == ["open", "open", "closed", "pending"]


def test_normalize_emails():
    df = pd.DataFrame({"customer_email": ["  JOHN@Example.COM ", "john@example.com"]})
    assert normalize_emails(df)["customer_email"].nunique() == 1


def test_fill_missing():
    df = pd.DataFrame({"subject": [None, "Hi"], "agent": ["Tom", None]})
    result = fill_missing(df)
    assert list(result["subject"]) == ["(no subject)", "Hi"]
    assert list(result["agent"]) == ["Tom", "unassigned"]


def test_strip_signature():
    body = "My box is late.\n--\nSent from my iPhone"
    assert strip_email_noise(body) == "My box is late."


def test_strip_quoted_reply():
    body = "Still no refund!\n\nOn Tue, Sep 01, 2026 at 9:00 AM Support wrote:\n> We're on it"
    assert strip_email_noise(body) == "Still no refund!"


def test_plain_body_is_unchanged():
    assert strip_email_noise("  Just a question.  ") == "Just a question."
