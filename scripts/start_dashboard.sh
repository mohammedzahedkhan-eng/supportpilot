#!/bin/sh
# Start the Streamlit dashboard (used by Docker Compose and by Render).
#
# Same PORT idea as start_api.sh: use $PORT if the platform sets it,
# otherwise Streamlit's usual 8501.
#   --server.address=0.0.0.0   accept connections from outside the container
#   --server.headless=true     don't open a browser or ask for an email
exec streamlit run src/supportpilot/dashboard.py \
  --server.address=0.0.0.0 \
  --server.port="${PORT:-8501}" \
  --server.headless=true \
  --browser.gatherUsageStats=false
