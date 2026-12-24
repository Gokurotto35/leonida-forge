#!/bin/sh
# Starts Leonida Forge and opens it in your browser (macOS and Linux). Keep the window open while you use it.
cd "$(dirname "$0")" || exit 1
for p in python3 python; do
  if "$p" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1; then
    exec "$p" -m leonida_forge "$@"
  fi
done
echo "Leonida Forge needs Python 3.10 or newer: https://www.python.org/downloads/"
exit 1
