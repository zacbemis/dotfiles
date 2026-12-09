#!/usr/bin/env bash
set -euo pipefail

notify() {
    if command -v notify-send >/dev/null 2>&1; then
        notify-send -t 2500 "Screen Recording" "$1" >/dev/null 2>&1 &
    fi
}

if pgrep -x wf-recorder >/dev/null 2>&1; then
    pkill -INT -x wf-recorder || true
    exit 0
fi

if ! command -v wf-recorder >/dev/null 2>&1; then
    notify "wf-recorder is not installed"
    printf 'wf-recorder is not installed\n' >&2
    exit 1
fi

videos_dir="${XDG_VIDEOS_DIR:-$HOME/Videos}"
mkdir -p "$videos_dir"

timestamp="$(date +%Y-%m-%d_%H-%M-%S)"
output="$videos_dir/recording-${timestamp}.mp4"
suffix=1
while [[ -e "$output" ]]; do
    output="$videos_dir/recording-${timestamp}-${suffix}.mp4"
    (( suffix += 1 ))
done

args=()
if command -v hyprctl >/dev/null 2>&1 && command -v jq >/dev/null 2>&1; then
    monitor="$(hyprctl monitors -j 2>/dev/null | jq -r '.[] | select(.focused) | .name' | head -n 1 || true)"
    if [[ -n "$monitor" ]]; then
        args+=(-o "$monitor")
    fi
fi

notify "Recording started"

set +e
wf-recorder "${args[@]}" -f "$output" >/dev/null 2>&1
status=$?
set -e

if (( status == 0 || status == 130 )) && [[ -s "$output" ]]; then
    notify "Saved to $(basename "$output")"
else
    notify "Recording failed"
    exit "$status"
fi
