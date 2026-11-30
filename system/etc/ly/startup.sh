#!/bin/sh
# Executed by Ly before taking control of the TTY (start_cmd in /etc/ly/config.ini).
# Applies the 16-color Linux VT palette generated from the current wallpaper.

PALETTE_FILE="${LY_PALETTE_FILE:-/home/zacb/.local/state/hypr/ly-palette.txt}"

if [ "${TERM:-}" = "linux" ] && [ -r "$PALETTE_FILE" ]; then
    i=0
    while IFS= read -r hex && [ "$i" -lt 16 ]; do
        case "$hex" in
            [0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F][0-9a-fA-F])
                printf '\033]P%x%s' "$i" "$hex"
                i=$((i + 1))
                ;;
        esac
    done < "$PALETTE_FILE"

    if [ "$i" -gt 0 ]; then
        printf '\033[2J\033[H'
    fi
fi
