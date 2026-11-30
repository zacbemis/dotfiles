#!/usr/bin/env bash
set -euo pipefail

CONFIG="${XDG_CONFIG_HOME:-$HOME/.config}"
STATE="${XDG_STATE_HOME:-$HOME/.local/state}/hypr"
CURRENT_LINK="$CONFIG/hypr/current_wallpaper"
TRANSITION_TYPE="${AWWW_TRANSITION_TYPE:-center}"
TRANSITION_FPS="${AWWW_TRANSITION_FPS:-60}"
FALLBACK_WALL_DIR="/usr/share/wallpapers/cachyos-wallpapers"

usage() {
    cat <<'EOF'
Usage:
  set-wallpaper.sh [--colors-only] <image-path>
  set-wallpaper.sh [--colors-only] [--dir <dir>] (--next | --prev | --random)
  set-wallpaper.sh --restore

Options:
  --next           Switch to the next wallpaper in the wallpaper directory
  --prev           Switch to the previous wallpaper in the wallpaper directory
  --random         Switch to a random wallpaper in the wallpaper directory
  --dir <dir>      Wallpaper directory (default: $WALL_DIR or ~/Pictures/wallpapers)
  --colors-only    Update current_wallpaper symlink and wallust colors without invoking awww
  --restore        Start awww-daemon if needed and restore current_wallpaper
  -h, --help       Show this help message
EOF
}

resolve_wall_dir() {
    local explicit_dir="${1:-}"
    if [[ -n "$explicit_dir" ]]; then
        printf '%s\n' "$explicit_dir"
        return 0
    fi
    if [[ -n "${WALL_DIR:-}" ]]; then
        printf '%s\n' "$WALL_DIR"
        return 0
    fi

    local default_dir="$HOME/Pictures/wallpapers"
    if [[ -d "$default_dir" ]] && [[ -n "$(find "$default_dir" -maxdepth 1 -type f \
        \( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' -o -iname '*.gif' -o -iname '*.bmp' -o -iname '*.avif' -o -iname '*.jxl' \) \
        -print -quit)" ]]; then
        printf '%s\n' "$default_dir"
        return 0
    fi

    if [[ -d "$FALLBACK_WALL_DIR" ]]; then
        printf '%s\n' "$FALLBACK_WALL_DIR"
        return 0
    fi

    printf '%s\n' "$default_dir"
}

list_wallpapers() {
    local dir="$1"
    [[ -d "$dir" ]] || {
        printf 'Wallpaper directory not found: %s\n' "$dir" >&2
        return 1
    }
    find "$dir" -maxdepth 1 -type f \
        \( -iname '*.png' -o -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.webp' -o -iname '*.gif' -o -iname '*.bmp' -o -iname '*.avif' -o -iname '*.jxl' \) \
        -print0 | LC_ALL=C sort -z
}

pick_wallpaper() {
    local mode="$1"
    local dir
    dir="$(realpath -- "$2" 2>/dev/null || printf '%s' "$2")"
    local -a files=()
    while IFS= read -r -d '' file; do
        files+=("$file")
    done < <(list_wallpapers "$dir")

    local count="${#files[@]}"
    if (( count == 0 )); then
        printf 'No wallpapers found in: %s\n' "$dir" >&2
        return 1
    fi

    local current=""
    if [[ -e "$CURRENT_LINK" ]]; then
        current="$(realpath -- "$CURRENT_LINK" 2>/dev/null || true)"
    fi

    local current_idx=-1
    local i
    for (( i = 0; i < count; i++ )); do
        if [[ "${files[$i]}" == "$current" ]]; then
            current_idx=$i
            break
        fi
    done

    case "$mode" in
        next)
            if (( current_idx < 0 )); then
                printf '%s\n' "${files[0]}"
            else
                printf '%s\n' "${files[(current_idx + 1) % count]}"
            fi
            ;;
        prev)
            if (( current_idx < 0 )); then
                printf '%s\n' "${files[count - 1]}"
            else
                printf '%s\n' "${files[(current_idx - 1 + count) % count]}"
            fi
            ;;
        random)
            if (( count == 1 )); then
                printf '%s\n' "${files[0]}"
            else
                local pick
                for _ in 1 2 3 4 5; do
                    pick=$(( RANDOM % count ))
                    if (( pick != current_idx )); then
                        break
                    fi
                done
                if (( pick == current_idx )); then
                    pick=$(( (current_idx + 1) % count ))
                fi
                printf '%s\n' "${files[$pick]}"
            fi
            ;;
        *)
            return 1
            ;;
    esac
}

ensure_awww_daemon() {
    if ! command -v awww >/dev/null 2>&1 || ! command -v awww-daemon >/dev/null 2>&1; then
        printf 'awww is not installed; install it (e.g. sudo pacman -S awww) or pass --colors-only\n' >&2
        return 1
    fi

    if awww query >/dev/null 2>&1; then
        return 0
    fi

    if [[ -n "${HYPRLAND_INSTANCE_SIGNATURE:-}" ]] && command -v hyprctl >/dev/null 2>&1; then
        hyprctl dispatch 'hl.dsp.exec_cmd("awww-daemon")' >/dev/null 2>&1 || setsid -f awww-daemon >/dev/null 2>&1 </dev/null
    else
        setsid -f awww-daemon >/dev/null 2>&1 </dev/null
    fi

    local attempt
    for (( attempt = 1; attempt <= 30; attempt++ )); do
        if awww query >/dev/null 2>&1; then
            return 0
        fi
        sleep 0.1
    done

    printf 'Timed out waiting for awww-daemon to become ready\n' >&2
    return 1
}

apply_wallpaper() {
    local img="$1"
    local transition="$2"
    ensure_awww_daemon
    awww img "$img" --transition-type "$transition" --transition-fps "$TRANSITION_FPS"
}

apply_colors() {
    local img="$1"
    if ! command -v wallust >/dev/null 2>&1; then
        printf 'wallust is not installed\n' >&2
        return 1
    fi

    # wallust.toml [hooks] reloads Hyprland after rendering templates.
    wallust run -q -s -d "$CONFIG/wallust" "$img"

    mkdir -p "$STATE"
    printf '%s\n' wallust > "$STATE/color-generator"
}

apply_ly_ascii() {
    local img="$1"
    local script_dir
    script_dir="$(cd "$(dirname "$0")" && pwd)"
    local generator="$script_dir/generate-ly-ascii.py"
    if [[ ! -f "$generator" ]]; then
        generator="$CONFIG/hypr/scripts/generate-ly-ascii.py"
    fi
    if [[ ! -f "$generator" ]] || ! command -v python3 >/dev/null 2>&1; then
        return 0
    fi
    python3 "$generator" "$img" \
        --dur-out "$STATE/ly-wallpaper.dur" \
        --palette-out "$STATE/ly-palette.txt" \
        || printf 'Warning: failed to update Ly ASCII background for %s\n' "$img" >&2
}

mode=""
explicit_dir=""
colors_only=0
img_arg=""

while (( $# > 0 )); do
    case "$1" in
        --next)
            mode="next"
            ;;
        --prev)
            mode="prev"
            ;;
        --random)
            mode="random"
            ;;
        --restore)
            mode="restore"
            ;;
        --colors-only)
            colors_only=1
            ;;
        --dir)
            shift
            [[ $# -gt 0 ]] || { printf '--dir requires a path\n' >&2; exit 2; }
            explicit_dir="$1"
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            if (( $# > 0 )); then
                img_arg="$1"
                shift
            fi
            break
            ;;
        -*)
            printf 'Unknown option: %s\n' "$1" >&2
            usage >&2
            exit 2
            ;;
        *)
            if [[ -n "$img_arg" ]]; then
                printf 'Unexpected extra argument: %s\n' "$1" >&2
                exit 2
            fi
            img_arg="$1"
            ;;
    esac
    shift
done

if command -v flock >/dev/null 2>&1; then
    lock_file="${XDG_RUNTIME_DIR:-/tmp}/set-wallpaper.lock"
    exec 9>"$lock_file"
    flock 9
fi

if [[ "$mode" == "restore" ]]; then
    ensure_awww_daemon
    awww_out="$(awww query 2>/dev/null || true)"
    if [[ -f "$CURRENT_LINK" && "$awww_out" != *"currently displaying: image:"* ]]; then
        resolved="$(realpath -- "$CURRENT_LINK")"
        awww img "$resolved" --transition-type none
    fi
    exit 0
fi

if [[ -n "$mode" ]]; then
    [[ -z "$img_arg" ]] || { printf 'Cannot combine --%s with an explicit image path\n' "$mode" >&2; exit 2; }
    wall_dir="$(resolve_wall_dir "$explicit_dir")"
    img="$(pick_wallpaper "$mode" "$wall_dir")"
else
    [[ -n "$img_arg" ]] || { usage >&2; exit 1; }
    [[ -f "$img_arg" ]] || { printf 'Wallpaper file not found: %s\n' "$img_arg" >&2; exit 1; }
    img="$(realpath -- "$img_arg")"
fi

mkdir -p "$CONFIG/hypr"
ln -sfn "$img" "$CURRENT_LINK"

if (( ! colors_only )); then
    apply_wallpaper "$img" "$TRANSITION_TYPE"
fi

apply_colors "$img"
apply_ly_ascii "$img"
