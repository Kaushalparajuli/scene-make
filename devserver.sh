#!/bin/sh
source .venv/bin/activate
export FLASK_APP=run.py
python -u -m flask run -p ${PORT:-8081}
