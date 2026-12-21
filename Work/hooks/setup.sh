#!/usr/bin/env bash
set -euo pipefail

mkdir -p /app
if [ -f /app/files/event_controller.zip ]; then
    unzip -q -o /app/files/event_controller.zip -d /app
fi
chown -R engineer:engineer /app/event_controller 2>/dev/null || true
