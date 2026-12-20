"""Cleaning pipeline: turn the messy helpdesk export into trustworthy data.

This is the "T" (Transform) in ETL: Extract -> Transform -> Load.
  Extract:   read the raw CSV exactly as the helpdesk exported it
  Transform: fix every problem we found in scripts/explore_data.py
  Load:      save the clean result (Step 6 will load it into a database)

Design rules used here (they're good habits on any data job):
  1. Never modify the raw file. Raw data stays untouched so we can always
     re-run the pipeline from scratch if we find a bug.
  2. One small function per problem. Each is easy to read, test and fix.
  3. Check the output before saving it (see validate()).

Run it with:  uv run python -m supportpilot.cleaning
"""

import re
from pathlib import Path

import pandas as pd

RAW_FILE = Path("data/raw/tickets.csv")
CLEAN_FILE = Path("data/clean/tickets.csv")

VALID_STATUSES = {"open", "pending", "closed"}

# The 4 date formats we found in the export. Writing each format out
# explicitly is what resolves the US-vs-Europe ambiguity:
#   "/" dates are always US (month first), "." dates are always European.
# Codes: %Y=2026  %m=09  %d=14  %H=17 (24h)  %I=05 (12h)  %M=minutes
#        %S=seconds  %p=AM/PM  %b=Sep
DATE_FORMATS = [
    "%Y-%m-%d %H:%M:%S",  # 2026-09-14 17:46:00
    "%m/%d/%Y %I:%M %p",  # 09/14/2026 05:46 PM
    "%d.%m.%Y %H:%M",     # 14.09.2026 17:46
    "%b %d, %Y",          # Sep 14, 2026   (date only, no time!)
]

# Regular expressions ("regex") describe text patterns.
#   \n     a line break          \s*   any amount of whitespace
#   --     two literal dashes    .+    one or more of any character
# A signature starts with a line containing only "--".
SIGNATURE_PATTERN = re.compile(r"\n\s*--\s*\n")
# A quoted earlier reply starts with a line like "On Tue, Sep 01, 2026 ... wrote:".
QUOTED_REPLY_PATTERN = re.compile(r"\n\s*On .+ wrote:")


# ---------------------------------------------------------------------------
# One function per problem
# ---------------------------------------------------------------------------

def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """Problem 1: the export repeats some tickets.

    keep="first" keeps the first copy of each ticket_id and drops the rest.
    """
    return df.drop_duplicates(subset="ticket_id", keep="first")


def parse_dates(df: pd.DataFrame) -> pd.DataFrame:
    """Problem 2: dates are text in 4 different formats.

    Strategy: try each format in turn. pd.to_datetime(..., errors="coerce")
    turns anything that doesn't match the format into NaT ("Not a Time",
    pandas' empty value for dates) instead of crashing. .fillna() then fills
    the still-empty rows with the next format's results.
    """
    raw = df["created_at"].str.strip()

    parsed = pd.to_datetime(raw, format=DATE_FORMATS[0], errors="coerce")
    for fmt in DATE_FORMATS[1:]:
        parsed = parsed.fillna(pd.to_datetime(raw, format=fmt, errors="coerce"))

    df = df.copy()  # work on a copy so we never change the caller's data
    df["created_at"] = parsed
    # Dates like "Sep 14, 2026" have no time, so pandas sets them to midnight.
    # We flag them, because "waiting for 48 hours" is less precise for them.
    df["date_only"] = raw.str.fullmatch(r"[A-Z][a-z]{2} \d{2}, \d{4}")
    return df


def normalize_status(df: pd.DataFrame) -> pd.DataFrame:
    """Problem 3: 'open', 'Open' and 'OPEN' should all be 'open'."""
    df = df.copy()
    df["status"] = df["status"].str.strip().str.lower()
    return df


def normalize_emails(df: pd.DataFrame) -> pd.DataFrame:
    """Problem 4: '  JOHN@EXAMPLE.COM ' and 'john@example.com' are one person."""
    df = df.copy()
    df["customer_email"] = df["customer_email"].str.strip().str.lower()
    return df


def fill_missing(df: pd.DataFrame) -> pd.DataFrame:
    """Problem 5: blank subjects and agents.

    We replace blanks with explicit labels instead of deleting rows: a ticket
    with no subject is still a real customer problem. An explicit
    "unassigned" also makes those tickets easy to find and count.
    """
    df = df.copy()
    df["subject"] = df["subject"].fillna("(no subject)")
    df["agent"] = df["agent"].fillna("unassigned")
    return df


def strip_email_noise(body: str) -> str:
    """Problem 6 (for ONE email body): remove signatures and quoted replies.

    re.split() cuts the text wherever the pattern matches; [0] keeps only the
    part before the first match, which is the customer's actual message.
    """
    body = SIGNATURE_PATTERN.split(body)[0]
    body = QUOTED_REPLY_PATTERN.split(body)[0]
    return body.strip()


def clean_bodies(df: pd.DataFrame) -> pd.DataFrame:
    """Problem 6 (for ALL rows): apply strip_email_noise to every body.

    .apply(function) runs the function once per row and collects the results.
    """
    df = df.copy()
    df["body"] = df["body"].apply(strip_email_noise)
    return df


# ---------------------------------------------------------------------------
# The pipeline: run every step in order
# ---------------------------------------------------------------------------

def clean_tickets(raw: pd.DataFrame) -> pd.DataFrame:
    """Run all cleaning steps. Each step takes a DataFrame and returns a new one."""
    df = remove_duplicates(raw)
    df = parse_dates(df)
    df = normalize_status(df)
    df = normalize_emails(df)
    df = fill_missing(df)
    df = clean_bodies(df)
    # Sort oldest-first now that dates are real dates (text can't sort correctly).
    return df.sort_values("created_at").reset_index(drop=True)


def validate(df: pd.DataFrame) -> None:
    """Check the cleaned data before saving it.

    `assert condition, message` stops the program with the message if the
    condition is False. Failing loudly here is much better than quietly
    saving bad data that ends up in the CEO's report.
    """
    assert df["ticket_id"].is_unique, "Duplicate ticket IDs remain"
    assert df["created_at"].notna().all(), "Some dates could not be parsed"
    assert set(df["status"]) <= VALID_STATUSES, f"Unexpected statuses: {set(df['status'])}"
    assert (df["customer_email"] == df["customer_email"].str.strip().str.lower()).all(), \
        "Some emails are not normalized"
    assert df[["subject", "agent", "body"]].notna().all().all(), "Missing values remain"
    assert not df["body"].str.contains("Sent from my iPhone").any(), "Signatures remain"
    assert not df["body"].str.contains("wrote:").any(), "Quoted replies remain"


def main() -> None:
    # Extract
    raw = pd.read_csv(RAW_FILE)

    # Transform
    clean = clean_tickets(raw)
    validate(clean)

    # Load (to a file for now; Step 6 loads it into a database)
    CLEAN_FILE.parent.mkdir(parents=True, exist_ok=True)
    clean.to_csv(CLEAN_FILE, index=False)  # index=False: don't save pandas' row numbers

    # Report what changed: always show your work
    print(f"Raw rows:          {len(raw):,}")
    print(f"Duplicates removed: {len(raw) - len(clean):,}")
    print(f"Clean rows:        {len(clean):,}")
    print(f"Date range:        {clean['created_at'].min():%Y-%m-%d} to {clean['created_at'].max():%Y-%m-%d}")
    print(f"Date-only rows:    {clean['date_only'].sum():,}")
    print(f"Unique customers:  {clean['customer_email'].nunique():,}")
    print(f"Statuses:          {clean['status'].value_counts().to_dict()}")
    avg_before = raw["body"].str.len().mean()
    avg_after = clean["body"].str.len().mean()
    print(f"Avg body length:   {avg_before:.0f} -> {avg_after:.0f} characters")
    print(f"\nAll checks passed. Saved to {CLEAN_FILE}")


if __name__ == "__main__":
    main()
