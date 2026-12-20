# Dockerfile: the recipe for SupportPilot's container image.
#
# An IMAGE is a frozen snapshot: a small Linux system + Python + our code +
# every library + the demo database. A CONTAINER is a running copy of it.
# Same image -> same behavior on your Mac, a teammate's laptop, or a cloud
# server. No more "works on my machine".
#
# Each instruction below adds a LAYER. Docker caches layers and reuses them
# when nothing they depend on has changed, so we order the steps from
# "rarely changes" (Python, libraries) to "often changes" (our code).
#
# Build it:  docker build -t supportpilot .
# Usually you won't run this by hand: `docker compose up --build` does it.

# 1. Start from an image that already has Python 3.12 and uv installed.
#    "slim" = a minimal Debian Linux, which keeps the image small.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

# 2. All following commands run inside /app in the container.
WORKDIR /app

# UV_COMPILE_BYTECODE: pre-compile Python files, so the app starts faster.
# UV_LINK_MODE=copy: copy files instead of linking (links don't work across
#   Docker's layers, and uv would print a warning).
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy

# 3. Install the libraries FIRST, using only the files that list them.
#    --frozen: use the exact versions in uv.lock, never re-resolve.
#    --no-install-project: libraries only, not our own code yet.
#    Why separately? This slow step (~1 min) is now cached, and only re-runs
#    when pyproject.toml or uv.lock change, not on every code edit.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project

# 4. Now copy our code and install the project itself (fast).
COPY src ./src
COPY scripts ./scripts
RUN uv sync --frozen

# 5. Build the demo database inside the image, using the same pipeline you
#    ran by hand: generate -> clean -> load -> label (free rules engine).
#    The generator uses a fixed random seed, so every build gets the
#    identical 8,795 tickets. Real client data is never in Git or the image.
RUN uv run python scripts/generate_data.py \
 && uv run python -m supportpilot.cleaning \
 && uv run python -m supportpilot.db \
 && uv run python -m supportpilot.classify --limit 100000

# 6. Put the project's virtual environment first on the PATH, so commands
#    like `fastapi` and `streamlit` work without `uv run` in front.
ENV PATH="/app/.venv/bin:$PATH"

# 7. Security: don't run as "root" (the all-powerful admin user). If an
#    attacker ever broke into the app, they'd only get this limited user.
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

# 8. Document the ports the app listens on (8000 = API, 8501 = dashboard).
EXPOSE 8000 8501

# 9. The default command when a container starts: the API, via
#    scripts/start_api.sh. It runs `fastapi run` (production mode: no
#    auto-reload, unlike `fastapi dev`) on --host 0.0.0.0, meaning "accept
#    connections from outside the container" (127.0.0.1 would only accept
#    them from inside it), on the port the cloud platform asks for ($PORT).
#    The dashboard uses the same image with scripts/start_dashboard.sh
#    (see compose.yaml and render.yaml).
CMD ["./scripts/start_api.sh"]
