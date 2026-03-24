#!/bin/bash
# Launch sqwr-dictate from the virtual environment
DIR="$(cd "$(dirname "$0")" && pwd)"
export PYTHONPATH="$DIR/src:$DIR/.venv/lib/python3.13/site-packages"
# Force arm64 Python (Framework) — /usr/local/bin/python3.13 is x86_64 (Rosetta)
PYTHON="/Library/Frameworks/Python.framework/Versions/3.13/bin/python3.13"
"$PYTHON" -m sqwr_dictate
