#!/bin/sh
# Avvio di MDMA su Linux (e, tramite avvia.command, su Mac).
cd "$(dirname "$0")" || exit 1

for candidate in python3.14 python3.13 python3.12 python3.11 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
        exec "$candidate" avvio.py "$@"
    fi
done

echo "Python non e' installato. Scaricalo da https://www.python.org/downloads/"
exit 1
