"""SupportPilot dashboard: the report as a web page Dana can click around.

Streamlit turns a plain Python script into a web page. Every st.something()
call adds one element to the page: a title, a number, a chart, a table.
No HTML, CSS or JavaScript needed.

How it gets its data: it does NOT open the database. It asks our API
(Step 8) over HTTP, like any other client would. That's a common design:

    Database  ->  API (api.py)  ->  Dashboard (this file)
                                ->  Slack bot, other apps, ... later

One API, many "front ends". If we change the database later, only the API
changes; the dashboard doesn't even notice.

Run it (two terminals, because two programs run at the same time):
  Terminal 1:  uv run fastapi dev src/supportpilot/api.py
  Terminal 2:  uv run streamlit run src/supportpilot/dashboard.py

Important Streamlit idea: the whole script re-runs from top to bottom
every time the user clicks or changes something. That's why the data
fetching below is cached, so a click doesn't call the API again.
"""

import os

import httpx
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

# Where the API lives. os.environ.get reads an environment variable and
# falls back to the default. On your laptop the default is right; in the
# cloud (Step 12) we'll set API_URL to the API's public address instead,
# without touching the code.
API_URL = os.environ.get("API_URL", "http://127.0.0.1:8000")

# The API needs a key (Step 10). load_dotenv() reads it from the .env file,
# the same file the API reads, so both sides agree on the key.
load_dotenv()
API_KEY = os.environ.get("SUPPORTPILOT_API_KEY", "")


# ---------------------------------------------------------------------------
# Getting data from the API.
#
# @st.cache_data remembers the answer for each path for 60 seconds (ttl =
# "time to live"). Clicks within that minute reuse the saved answer instead
# of calling the API again, so the page stays fast.
# ---------------------------------------------------------------------------
@st.cache_data(ttl=60)
def get(path: str):
    # httpx sends the HTTP request, just like your browser did on /docs.
    # The key travels in the X-API-Key header, never in the URL: URLs end
    # up in browser history and server logs.
    response = httpx.get(f"{API_URL}{path}", headers={"X-API-Key": API_KEY}, timeout=10)
    # raise_for_status() turns an error reply (like 404 or 500) into a
    # Python exception, so we never silently show wrong data.
    response.raise_for_status()
    return response.json()  # JSON text -> Python lists and dicts


# ---------------------------------------------------------------------------
# Page setup. set_page_config must be the first Streamlit call.
# layout="wide" uses the full browser width.
# ---------------------------------------------------------------------------
st.set_page_config(page_title="SupportPilot", page_icon="☕", layout="wide")
st.title("SupportPilot: Brew & Bean support")

# If the API isn't running, show a friendly message instead of a crash.
try:
    summary = get("/summary")
except httpx.HTTPStatusError as error:
    # The API answered, but said no: usually a missing or wrong key.
    st.error(f"The API refused the request ({error.response.status_code}): "
             f"{error.response.json().get('detail')} Check SUPPORTPILOT_API_KEY in .env.")
    st.stop()
except httpx.HTTPError:
    st.error(f"Can't reach the API at {API_URL}. Start it first with:  "
             "uv run fastapi dev src/supportpilot/api.py")
    st.stop()  # stop drawing the rest of the page

st.caption(f"Data as of {summary['as_of']}")

# Fetch everything else the page needs. pd.DataFrame turns the list of
# dicts from the API into a table, which Streamlit knows how to draw.
urgent = pd.DataFrame(get("/urgent"))
weekly = pd.DataFrame(get("/weekly-volume"))
categories = pd.DataFrame(get("/categories"))
agents = pd.DataFrame(get("/agents"))

# ---------------------------------------------------------------------------
# 1. Headline numbers. st.columns(4) makes 4 side-by-side boxes, and
#    st.metric shows a big number with a label.
# ---------------------------------------------------------------------------
statuses = summary["tickets_by_status"]
col1, col2, col3, col4 = st.columns(4)
col1.metric("Open", f"{statuses.get('open', 0):,}")
col2.metric("Pending", f"{statuses.get('pending', 0):,}")
col3.metric("Overdue (48h+)", f"{summary['overdue']:,}")
col4.metric("Urgent and open", f"{len(urgent):,}")

# ---------------------------------------------------------------------------
# 2. Act now: the urgent list. This is what agents look at first, so it
#    goes at the top. A dropdown lets them filter by category.
# ---------------------------------------------------------------------------
st.header("Act now: urgent open tickets")
if urgent.empty:
    st.success("No urgent tickets are open.")
else:
    options = ["All"] + sorted(urgent["category"].unique())
    choice = st.selectbox("Category", options)
    shown = urgent if choice == "All" else urgent[urgent["category"] == choice]
    # hide_index=True hides pandas' row numbers (0, 1, 2...), which mean
    # nothing to Dana.
    st.dataframe(shown, hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# 3. Trends, two charts side by side.
#    set_index tells the chart which column goes along the bottom (x axis).
# ---------------------------------------------------------------------------
left, right = st.columns(2)
with left:
    st.subheader("Tickets per week")
    st.line_chart(weekly.set_index("week_starting")["tickets"])
with right:
    st.subheader("What customers complain about")
    if categories.empty:
        st.info("No labels yet. Run: uv run python -m supportpilot.classify --limit 9000")
    else:
        st.bar_chart(categories.set_index("category")["tickets"])

# ---------------------------------------------------------------------------
# 4. Team workload: who has a backlog?
# ---------------------------------------------------------------------------
st.header("Team workload")
st.bar_chart(agents.set_index("agent")[["closed", "still_open"]], stack=True)
unassigned = agents.loc[agents["agent"] == "unassigned", "still_open"].sum()
if unassigned:
    st.warning(f"{unassigned:,} open tickets have no agent at all. "
               "Nobody will answer them unless they are assigned.")

# ---------------------------------------------------------------------------
# 5. Overdue tickets, with a slider to choose how many to show.
#    The slider's value goes straight into the API's ?limit= parameter.
# ---------------------------------------------------------------------------
st.header("Overdue tickets (oldest first)")
limit = st.slider("How many to show", min_value=5, max_value=100, value=20, step=5)
overdue = get(f"/overdue?limit={limit}")
st.dataframe(pd.DataFrame(overdue["tickets"]), hide_index=True, width="stretch")

# ---------------------------------------------------------------------------
# 6. Repeat customers: people who keep writing in, at risk of leaving.
# ---------------------------------------------------------------------------
st.header("Customers who keep writing in")
st.dataframe(pd.DataFrame(get("/repeat-customers")), hide_index=True, width="stretch")
