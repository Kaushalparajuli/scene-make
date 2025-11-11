#!/bin/bash
set -ex
export FLASK_APP=run.py
export FLASK_DEBUG=1
source .venv/bin/activate
echo "Starting Flask server in foreground for debugging..."
flask run --host=0.0.0.0 --port=8080
