#!/bin/sh
set -eu

cd /app
# The builder may expand the ZIP into a directory with the same name.
for base in data/task files; do
    if [ -f "$base/event_controller.zip" ]; then
        unzip -qo "$base/event_controller.zip" -d /app
        break
    fi
    src="$base/event_controller"
    if [ -f "$src/event_controller/src/main.c" ]; then
        src="$src/event_controller"
    fi
    if [ -f "$src/src/main.c" ]; then
        mkdir -p event_controller
        cp -R "$src/." event_controller/
        break
    fi
done

if [ ! -f event_controller/src/main.c ]; then
    echo "Missing event_controller project in /app/data/task or /app/files" >&2
    exit 1
fi
# Leave the platform's read-only handouts untouched.
chown -R engineer:engineer event_controller
chmod -R u+rwX event_controller
