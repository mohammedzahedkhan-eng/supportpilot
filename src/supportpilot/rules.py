"""Free, rule-based ticket labeling: no AI, no API, no cost.

This labels tickets by looking for keywords, e.g. "refund" -> billing.

Why have this when we also have an AI classifier?
  - It's free and instant, so the project works without any paid account.
  - It's a "baseline": a simple method to compare the AI against. A real FDE
    asks "is the AI actually better than simple rules, and by how much?"
    before spending the client's money on it.
  - It's transparent: every label says exactly which keyword caused it.

Its weakness: it only knows the words we list. "My parcel never showed up"
contains none of our shipping keywords, so it would be labeled "other".
An AI understands meaning, not just exact words. That's the trade-off.
"""

from supportpilot.labels import TicketLabels

# Checked IN ORDER: the first category with a matching keyword wins.
# Order matters: "Cancel my subscription" must be cancellation, not
# subscription, so cancellation comes before subscription.
CATEGORY_KEYWORDS = [
    ("health_safety",   ["allergic", "allergy", "felt sick", "health", "nuts"]),
    ("cancellation",    ["cancel", "disputing", "i'm done"]),
    ("billing",         ["charged", "charge", "refund", "billed", "billing"]),
    ("shipping",        ["arrive", "tracking", "delivered", "delivery", "package",
                         "box", "lost", "crushed", "where is my order"]),
    ("product_quality", ["taste", "tasted", "burnt", "stale", "roast", "decaf"]),
    ("account",         ["log in", "logging", "login", "password", "website"]),
    ("subscription",    ["pause", "skip", "address", "subscription"]),
]

# Words that signal an angry customer (all checked in lowercase).
ANGRY_SIGNS = ["!!", "ridiculous", "again", "😡", "disputing", "very disappointed",
               "i'm done", "cancel"]
# Words that signal a problem (negative), and a friendly tone (positive).
NEGATIVE_SIGNS = ["still", "never", "wrong", "stale", "burnt", "crushed", "lost",
                  "late", "not", "can't", "☹️"]
POSITIVE_SIGNS = ["thanks", "thank you", "love"]

# Dana's definition of "urgent", written as rules.
URGENT_CATEGORIES = {"health_safety", "cancellation"}
URGENT_BILLING_WORDS = ["twice", "refund"]


def find_keyword(text: str, keywords: list[str]) -> str | None:
    """Return the first keyword found in text, or None if none match."""
    for word in keywords:
        if word in text:
            return word
    return None


def label_with_rules(subject: str, body: str) -> TicketLabels:
    """Label one ticket using keyword rules. Same output shape as the AI."""
    text = f"{subject} {body}".lower()  # lowercase so "Refund" matches "refund"

    # 1. Category: the first category whose keyword appears in the text.
    category, matched = "other", None
    for name, keywords in CATEGORY_KEYWORDS:
        matched = find_keyword(text, keywords)
        if matched:
            category = name
            break

    # 2. Sentiment: check the strongest signal first.
    if find_keyword(text, ANGRY_SIGNS):
        sentiment = "angry"
    elif find_keyword(text, NEGATIVE_SIGNS) or category not in ("subscription", "other"):
        sentiment = "negative"
    elif find_keyword(text, POSITIVE_SIGNS):
        sentiment = "positive"
    else:
        sentiment = "neutral"

    # 3. Urgency: Dana's rules from docs/REQUIREMENTS.md.
    if category in URGENT_CATEGORIES:
        urgency = "urgent"
    elif category == "billing" and find_keyword(text, URGENT_BILLING_WORDS):
        urgency = "urgent"
    elif category in ("subscription", "other"):
        urgency = "low"
    else:
        urgency = "normal"

    reason = f"Matched keyword '{matched}'." if matched else "No keyword matched."
    return TicketLabels(category=category, sentiment=sentiment, urgency=urgency, reason=reason)
