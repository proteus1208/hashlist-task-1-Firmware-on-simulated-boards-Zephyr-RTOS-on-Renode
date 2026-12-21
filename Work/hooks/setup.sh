#!/usr/bin/env bash
set -euo pipefail

cd /app
# The builder may expand the upload into a directory named after the ZIP.
if [[ -f files/event_controller.zip ]]; then
    unzip -qo files/event_controller.zip -d /app
else
    source_dir=files/event_controller
    if [[ -d "$source_dir/event_controller" ]]; then
        source_dir="$source_dir/event_controller"
    fi
    mkdir -p event_controller
    cp -R "$source_dir/." event_controller/
fi

test -f event_controller/src/main.c
# The builder supplies read-only handouts. Protect writable copies on local runs.
if [[ -w files ]]; then
    chown -R root:root files
    chmod -R a+rX,a-w files
fi
chown -R engineer:engineer event_controller
chmod -R u+rwX event_controller
