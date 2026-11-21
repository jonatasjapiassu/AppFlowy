#!/bin/bash
# Acorda o John com duas palmas (Mac). Dois cliques neste arquivo.
cd "$(dirname "$0")" || exit 1
PY=python3
if [ -x "$HOME/.openjarvis/.venv/bin/python" ]; then
    PY="$HOME/.openjarvis/.venv/bin/python"
fi
exec "$PY" palmas.py "$@"
