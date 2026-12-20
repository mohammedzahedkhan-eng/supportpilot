"""Generate a realistic, messy fake helpdesk export for Brew & Bean.

This simulates the CSV that Dana exports from her helpdesk tool.
Real client data must never be committed to Git, so we build and test
the pipeline on fake data that has the same problems as the real thing.

Run it with:  uv run python scripts/generate_data.py
"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

from faker import Faker

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
SEED = 42                                   # same seed -> same "random" data every run
START_DATE = datetime(2026, 9, 1)           # first day of the export
DAYS = 91                                   # September, October, November
EXPORT_TIME = datetime(2026, 11, 30, 18, 0) # when Dana clicked "Export"
OUTPUT_FILE = Path("data/raw/tickets.csv")

fake = Faker()
Faker.seed(SEED)
random.seed(SEED)

# ---------------------------------------------------------------------------
# What customers write about. Each entry: (weight, subjects, bodies)
# A higher weight means that kind of ticket shows up more often.
# ---------------------------------------------------------------------------
TICKET_TYPES = [
    (35,  # shipping problems: Dana's gut feeling was right
     ["Where is my order?", "Package not arrived", "Late delivery", "Damaged box", ""],
     ["My order #{order} was supposed to arrive {days} days ago and I still have nothing. Can you check?",
      "Tracking for order #{order} hasn't updated in a week. Is it lost?",
      "The box arrived crushed and coffee beans were everywhere 😡",
      "Delivered to the wrong address AGAIN. Order #{order}."]),
    (15,  # billing
     ["Charged twice!!", "Billing problem", "Refund?", ""],
     ["I was charged twice for my subscription this month. Please refund the extra charge ASAP.",
      "Still waiting on the refund you promised 2 weeks ago for order #{order}.",
      "Why was I billed $34.99 when my plan is $24.99?"]),
    (20,  # subscription changes (questions, not complaints)
     ["Pause subscription", "Change address", "Skip next delivery", "question"],
     ["How do I pause my subscription for a month? Going on vacation ✈️",
      "I moved, please update my shipping address to {address}.",
      "Can I skip next month's delivery? Thanks!"]),
    (15,  # product quality
     ["Coffee tastes off", "Wrong roast", "Stale beans", ""],
     ["The Ethiopian roast this month tasted burnt. Not what I'm used to.",
      "I ordered decaf but got regular. I can't drink caffeine!",
      "Beans were stale, the roast date was 3 months ago ☹️"]),
    (8,   # website / account
     ["Can't log in", "Password reset not working"],
     ["The password reset email never arrives.",
      "Your website keeps logging me out when I try to check out."]),
    (5,   # angry, threatening to cancel
     ["Cancel my subscription", "I'm done", "VERY DISAPPOINTED"],
     ["Third late delivery in a row. Cancel my subscription or I'm disputing the charge with my bank.",
      "This is ridiculous. If this isn't fixed today I'm cancelling."]),
    (1,   # health: rare but the most urgent
     ["Allergic reaction", "Health concern"],
     ["My son had an allergic reaction after drinking your hazelnut blend. Does it contain nuts??",
      "I felt sick after drinking the new blend. What exactly is in it?"]),
]
WEIGHTS = [t[0] for t in TICKET_TYPES]

AGENTS = ["Priya", "Tom", "Alex", "Jordan"]

# Different exports/integrations wrote dates in different formats.
# Note: 03/04/2026 means March 4 in the US format but 3 April in the European one!
DATE_FORMATS = [
    "%Y-%m-%d %H:%M:%S",   # 2026-09-14 09:23:00   (ISO-style)
    "%m/%d/%Y %I:%M %p",   # 09/14/2026 09:23 AM   (US)
    "%d.%m.%Y %H:%M",      # 14.09.2026 09:23      (European)
    "%b %d, %Y",           # Sep 14, 2026          (no time at all!)
]

# A pool of customers. Fewer customers than tickets means some write in more than once.
CUSTOMERS = [(fake.name(), fake.email()) for _ in range(4000)]


def tickets_for_day(day: datetime) -> int:
    """How many tickets arrive on a given day (Mondays and November are busier)."""
    base = 70
    if day.weekday() == 0:  # 0 = Monday: weekend backlog
        base *= 2
    if day.month == 11:     # holiday-gift season ramps up
        base *= 1.6
    return max(0, int(random.gauss(base, base * 0.15)))


def messy_email(email: str) -> str:
    """Some exports have uppercase emails or stray spaces."""
    if random.random() < 0.08:
        email = email.upper()
    if random.random() < 0.05:
        email = f"  {email} "
    return email


def messy_body(body: str, name: str, created: datetime) -> str:
    """Add the junk real emails contain: signatures and quoted replies."""
    if random.random() < 0.30:
        body += f"\n\n--\n{name}\nSent from my iPhone"
    if random.random() < 0.20:
        body += (f"\n\nOn {created:%a, %b %d, %Y} Brew & Bean Support wrote:\n"
                 "> Thanks for reaching out! We'll look into it.\n> - The Brew & Bean Team")
    return body


def pick_status(created: datetime) -> str:
    """Recent tickets are mostly open; a few old ones were forgotten (overdue!)."""
    age = EXPORT_TIME - created
    if age < timedelta(days=2):
        status = random.choice(["open", "open", "pending", "closed"])
    else:
        status = "open" if random.random() < 0.04 else "closed"
    # The helpdesk is inconsistent about capitalization.
    return random.choice([status, status.capitalize(), status.upper()])


def make_ticket(ticket_number: int, created: datetime) -> dict:
    """Build one ticket as a dictionary (one row of the CSV)."""
    _, subjects, bodies = random.choices(TICKET_TYPES, weights=WEIGHTS)[0]
    name, email = random.choice(CUSTOMERS)

    body = random.choice(bodies).format(
        order=random.randint(10000, 99999),
        days=random.randint(3, 14),
        address=fake.address().replace("\n", ", "),
    )
    status = pick_status(created)

    return {
        "ticket_id": f"TKT-{ticket_number:06d}",
        "created_at": created.strftime(random.choice(DATE_FORMATS)),
        "customer_email": messy_email(email),
        "subject": random.choice(subjects),
        "body": messy_body(body, name, created),
        "status": status,
        # Open tickets are often unassigned.
        "agent": "" if status.lower() == "open" and random.random() < 0.5 else random.choice(AGENTS),
    }


def main() -> None:
    rows = []
    ticket_number = 1
    for day_offset in range(DAYS):
        day = START_DATE + timedelta(days=day_offset)
        for _ in range(tickets_for_day(day)):
            created = day + timedelta(seconds=random.randint(0, 86399))
            if created > EXPORT_TIME:
                continue
            rows.append(make_ticket(ticket_number, created))
            ticket_number += 1

    # The export sometimes includes the same ticket twice.
    for row in random.sample(rows, k=len(rows) // 50):
        rows.insert(random.randint(0, len(rows)), dict(row))

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT_FILE.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows):,} rows to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
