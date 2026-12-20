"""Tests for the free keyword labeler (rules.py).

These double as a written record of how the rules behave, including one
known weakness (marked xfail below).
"""

import pytest

from supportpilot.rules import label_with_rules


# @pytest.mark.parametrize runs the same test once per row of examples.
# It's a compact way to check many cases without copying the test.
@pytest.mark.parametrize("subject, body, category, urgency", [
    ("Charged twice!!", "I was charged twice this month.", "billing", "urgent"),
    ("Refund?", "Still waiting on my refund.", "billing", "urgent"),
    ("Allergic reaction", "My son is allergic and felt sick.", "health_safety", "urgent"),
    ("Cancel my subscription", "Please cancel it today.", "cancellation", "urgent"),
    ("Where is my order?", "Tracking hasn't updated.", "shipping", "normal"),
    ("Burnt", "This roast tasted burnt.", "product_quality", "normal"),
    ("Login", "Password reset is not working.", "account", "normal"),
    ("Holiday", "How do I pause my subscription?", "subscription", "low"),
    ("Hello", "Do you sell gift cards?", "other", "low"),
])
def test_category_and_urgency(subject, body, category, urgency):
    labels = label_with_rules(subject, body)
    assert labels.category == category
    assert labels.urgency == urgency


def test_cancellation_beats_subscription():
    # "Cancel my subscription" mentions both. Order in CATEGORY_KEYWORDS
    # makes cancellation (urgent) win, which is what Dana wants.
    assert label_with_rules("Cancel my subscription", "").category == "cancellation"


def test_angry_customer():
    assert label_with_rules("", "This is ridiculous!!").sentiment == "angry"


def test_reason_names_the_keyword():
    labels = label_with_rules("", "I want a refund")
    assert "refund" in labels.reason


# xfail = "expected to fail". It documents a known bug without breaking the
# test run. When someone fixes the rules, pytest reports it as XPASS, a
# reminder to remove the mark.
@pytest.mark.xfail(reason="Known weakness: 'delivery' matches shipping before 'skip' matches subscription")
def test_skip_a_delivery_is_a_subscription_question():
    assert label_with_rules("", "Can I skip next month's delivery?").category == "subscription"
