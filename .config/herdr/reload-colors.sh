#!/usr/bin/env bash
set -euo pipefail

# Keep bars/inactive tabs/sidebar on the normal terminal background, with
# selected tabs/sidebar rows on a contrasting wallpaper-accent tint.
python3 "$(dirname -- "${BASH_SOURCE[0]}")/sync-colors.py" || true

# SIGWINCH makes attached clients re-query the host terminal's ANSI palette,
# also refreshing the palette inherited by their panes. Never signal headless
# Herdr servers.
pids=$(ps -u "$(id -u)" -o pid=,comm=,tty= |
    awk '$2 == "herdr" && $3 != "?" { print $1 }')

if [[ -n "$pids" ]]; then
    # Give the host terminal (Alacritty/Kitty) a moment to apply its new palette.
    sleep 0.2
fi

# Always notify the running Herdr server so detached sessions pick up the
# updated custom selection colors on reattach, too.
herdr server reload-config >/dev/null 2>&1 || true

[[ -n "$pids" ]] || exit 0
while IFS= read -r pid; do
    kill -WINCH "$pid" 2>/dev/null || true
done <<< "$pids"
