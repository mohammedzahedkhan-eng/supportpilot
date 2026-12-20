#!/bin/sh
# Start the API in production mode (used by the Docker image).
#
# Cloud platforms tell the app which port to use through the PORT environment
# variable (Render uses 10000). ${PORT:-8000} means "use $PORT if it's set,
# otherwise 8000", so the same script works locally and in the cloud.
#
# `exec` replaces this script with the server process, so stop signals
# (Ctrl+C, or the platform shutting down) reach the server directly.
exec fastapi run src/supportpilot/api.py --host 0.0.0.0 --port "${PORT:-8000}"
