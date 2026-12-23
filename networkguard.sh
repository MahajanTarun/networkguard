#!/bin/sh
# Shortcut: ./networkguard.sh start | update | status | check <site> | stop
cd "$(dirname "$0")" && PYTHONPATH=controller exec python3 -m networkguard.home "$@"
