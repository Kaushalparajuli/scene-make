#!/bin/bash
set -ex
export FLASK_APP=run.py
source .venv/bin/activate
echo "Starting Flask server..."
python run.py
