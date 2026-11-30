#!/usr/bin/env bash
set -euo pipefail

CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/hypr"
WALLPAPER="$CONFIG/hypr/current_wallpaper"
HYPR_COLORS="$CONFIG/hypr/colors/colors.conf"
ALACRITTY_COLORS="$CONFIG/alacritty/colors.toml"
HERDR_COLORS="$CONFIG/herdr/colors.conf"
QUICKSHELL_COLORS="$CONFIG/quickshell/colors.css"
generator=wallust

if [[ -s "$STATE/color-generator" ]]; then
    generator="$(< "$STATE/color-generator")"
fi

case "$generator" in
    wallust|pywal|matugen)
        if [[ "$generator" != "wallust" ]]; then
            printf 'Migrating retired color generator %s to wallust\n' "$generator" >&2
        fi
        # Wallust's generated files persist on disk across logins; only regenerate
        # if a consumer color file is missing and a current wallpaper exists.
        if [[ (! -s "$HYPR_COLORS" || ! -s "$ALACRITTY_COLORS" || ! -s "$HERDR_COLORS" || ! -s "$QUICKSHELL_COLORS") && -f "$WALLPAPER" ]]; then
            command -v wallust >/dev/null 2>&1 || {
                printf 'wallust is not installed; skipping color restoration\n' >&2
                exit 0
            }
            resolved="$(realpath -- "$WALLPAPER")"
            wallust run -q -s -d "$CONFIG/wallust" "$resolved"
            mkdir -p "$STATE"
            printf '%s\n' wallust > "$STATE/color-generator"
        fi
        ;;
    *)
        printf 'Unknown color generator: %s; leaving existing colors intact\n' "$generator" >&2
        exit 1
        ;;
esac

if [[ (! -s "$STATE/ly-wallpaper.dur" || ! -s "$STATE/ly-palette.txt") && -f "$WALLPAPER" ]]; then
    ly_gen="$CONFIG/hypr/scripts/generate-ly-ascii.py"
    if [[ -f "$ly_gen" ]] && command -v python3 >/dev/null 2>&1; then
        resolved="$(realpath -- "$WALLPAPER")"
        python3 "$ly_gen" "$resolved" \
            --dur-out "$STATE/ly-wallpaper.dur" \
            --palette-out "$STATE/ly-palette.txt" \
            || printf 'Warning: failed to restore Ly ASCII background\n' >&2
    fi
fi
