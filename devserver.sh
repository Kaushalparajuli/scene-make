#!/bin/sh
source .venv/bin/activate
export FLASK_APP=run.py
export FLASK_DEBUG=1
python -u -m flask run -p ${PORT:-8081} > flask.log 2>&1
