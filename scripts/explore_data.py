"""Explore the raw helpdesk export and report every data-quality problem.

This is "data profiling": looking at data BEFORE building anything on it.
Each check below prints what it found and explains why it matters.

Run it with:  uv run python scripts/explore_data.py
"""

# pandas is the standard Python library for tables of data.
# "as pd" gives it a short nickname; everyone uses this one.
import pandas as pd

RAW_FILE = "data/raw/tickets.csv"


def section(title: str) -> None:
    """Print a heading so the output is easy to read."""
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def main() -> None:
    # -----------------------------------------------------------------------
    # 1. Load the CSV into a DataFrame (a table that lives in memory).
    #    Each CSV column becomes a DataFrame column; each line becomes a row.
    # -----------------------------------------------------------------------
    df = pd.read_csv(RAW_FILE)

    section("1. SIZE")
    # .shape is a pair: (number of rows, number of columns)
    rows, cols = df.shape
    print(f"{rows:,} rows and {cols} columns")
    # .columns lists the column names
    print("Columns:", list(df.columns))

    # -----------------------------------------------------------------------
    # 2. First look: the first 5 rows.
    # -----------------------------------------------------------------------
    section("2. FIRST 5 ROWS")
    # .head() returns the first 5 rows. We hide the long "body" column
    # here so the table fits on screen; we look at bodies in check 8.
    print(df.drop(columns=["body"]).head())

    # -----------------------------------------------------------------------
    # 3. Missing values.
    #    .isna() marks each empty cell as True; .sum() counts the Trues
    #    per column (Python treats True as 1 and False as 0).
    # -----------------------------------------------------------------------
    section("3. MISSING VALUES (empty cells per column)")
    missing = df.isna().sum()
    print(missing)
    print(f"\n-> {missing['subject']:,} tickets have no subject. "
          "We can't rely on the subject alone to categorize tickets.")
    print(f"-> {missing['agent']:,} tickets have no agent. "
          "Nobody owns them, so they're at risk of being forgotten.")

    # -----------------------------------------------------------------------
    # 4. Inconsistent categories.
    #    df["status"] selects one column. .value_counts() counts each
    #    distinct value, most common first.
    # -----------------------------------------------------------------------
    section("4. STATUS VALUES (should be just: open, pending, closed)")
    print(df["status"].value_counts())
    print(f"\n-> {df['status'].nunique()} different spellings for 3 real statuses. "
          "Counting 'open' tickets would miss 'Open' and 'OPEN'.")
    # .str gives access to text methods; .lower() makes everything lowercase.
    print("\nAfter lowercasing, the real picture:")
    print(df["status"].str.lower().value_counts())

    # -----------------------------------------------------------------------
    # 5. Duplicate tickets.
    #    .duplicated() is True for every row whose ticket_id appeared earlier.
    # -----------------------------------------------------------------------
    section("5. DUPLICATE TICKETS")
    dup_count = df["ticket_id"].duplicated().sum()
    print(f"{dup_count:,} rows repeat a ticket_id that already appeared.")
    print("-> Without removing them, every count and chart would be inflated.")
    # Show one example: pick the first duplicated ID and display all its rows.
    example_id = df.loc[df["ticket_id"].duplicated(), "ticket_id"].iloc[0]
    print(f"\nExample, every row for {example_id}:")
    print(df[df["ticket_id"] == example_id].drop(columns=["body"]))

    # -----------------------------------------------------------------------
    # 6. Messy dates.
    #    .sample(10, random_state=1) picks 10 random rows; random_state is a
    #    seed, so you see the same 10 every run.
    # -----------------------------------------------------------------------
    section("6. DATE FORMATS (10 random examples)")
    print(df["created_at"].sample(10, random_state=1).to_string())
    print("\n-> At least 4 formats. Some have no time at all ('Sep 14, 2026').")
    print("-> Danger: '03/04/2026' is March 4 (US) but 3 April (Europe).")
    print("-> Pandas sees these as plain text, so we can't sort by date or")
    print("   calculate 'waiting more than 48 hours' until we fix them.")

    # -----------------------------------------------------------------------
    # 7. Messy customer emails.
    #    .nunique() counts unique values. .str.strip() removes spaces at the
    #    edges. If cleaning shrinks the count, the same person was being
    #    counted as several different customers.
    # -----------------------------------------------------------------------
    section("7. CUSTOMER EMAILS")
    raw_unique = df["customer_email"].nunique()
    clean_unique = df["customer_email"].str.strip().str.lower().nunique()
    print(f"Unique emails as written:          {raw_unique:,}")
    print(f"Unique emails after strip + lower: {clean_unique:,}")
    print(f"-> {raw_unique - clean_unique:,} 'customers' are really the same people "
          "written differently.")
    print("-> Repeat-customer detection would miss them unless we clean emails.")

    # How many customers wrote in more than once (after cleaning)?
    emails = df["customer_email"].str.strip().str.lower()
    tickets_per_customer = emails.value_counts()
    repeaters = (tickets_per_customer > 1).sum()
    print(f"\n{repeaters:,} customers wrote in more than once. "
          f"The most active wrote {tickets_per_customer.max()} times.")

    # -----------------------------------------------------------------------
    # 8. Junk inside email bodies.
    #    .str.contains("text") is True for rows whose body includes that text.
    #    df[ True/False list ] keeps only the True rows ("boolean filtering").
    # -----------------------------------------------------------------------
    section("8. EMAIL BODIES")
    has_signature = df["body"].str.contains("Sent from my iPhone")
    has_thread = df["body"].str.contains("wrote:")
    print(f"{has_signature.sum():,} bodies contain a phone signature")
    print(f"{has_thread.sum():,} bodies contain a quoted earlier reply")

    print("\nExample body (between the lines):")
    print("-" * 40)
    # .iloc[0] takes the first matching row by position.
    print(df.loc[has_signature & has_thread, "body"].iloc[0])
    print("-" * 40)
    print("-> Signatures and quoted replies are noise for the AI, cost money")
    print("   (more text = more tokens), and contain customer names (privacy!).")

    # -----------------------------------------------------------------------
    # 9. Summary: the to-do list for Step 5.
    # -----------------------------------------------------------------------
    section("SUMMARY: PROBLEMS TO FIX IN STEP 5")
    print("1. Remove duplicate tickets")
    print("2. Parse 4 date formats into real dates")
    print("3. Normalize status to: open / pending / closed")
    print("4. Normalize emails (strip spaces, lowercase)")
    print("5. Handle blank subjects and unassigned agents")
    print("6. Strip signatures and quoted replies from bodies")


# Only run main() when this file is run directly (not when imported).
if __name__ == "__main__":
    main()
