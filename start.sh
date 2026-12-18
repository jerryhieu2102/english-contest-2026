#!/bin/sh
set -eu
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -c 'import aiohttp' || .venv/bin/python -m pip --disable-pip-version-check install -r requirements.txt
exec .venv/bin/python server.py
