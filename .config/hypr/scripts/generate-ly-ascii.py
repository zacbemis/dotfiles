#!/usr/bin/env python3
"""Convert a wallpaper image into a 16-color ASCII .dur file and Linux VT palette for Ly."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

# Inverse of Ly v1.4.1 DurFile.zig `durcolor_table_to_color16` (ANSI 0..15 -> dur fg index).
ANSI_TO_DUR_FG = (0, 5, 3, 7, 2, 6, 4, 8, 9, 13, 11, 15, 10, 14, 12, 16)

# Pure 7-bit ASCII luminance ramp (dark -> bright) so every Linux console font renders cleanly.
ASCII_RAMP = " .,:;-~=+*x#%@"

# Palette slots reserved so Ly's UI chrome stays readable regardless of wallpaper.
#   0  -> terminal/box background (darkened wallpaper shadow)
#   7  -> Ly foreground text (crisp light neutral)
#   8  -> Ly box border (wallpaper-tinted mid-gray)
#   9  -> Ly error text (bright red)
#   15 -> bright white highlights
LEARNED_SLOTS = (1, 2, 3, 4, 5, 6, 10, 11, 12, 13, 14)

DEFAULT_STATE_DIR = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state")) / "hypr"
DEFAULT_WALLPAPER = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "hypr/current_wallpaper"
DEFAULT_DUR_PATH = DEFAULT_STATE_DIR / "ly-wallpaper.dur"
DEFAULT_PALETTE_PATH = DEFAULT_STATE_DIR / "ly-palette.txt"

RGB = tuple[int, int, int]


def clamp_byte(value: float) -> int:
    return max(0, min(255, int(round(value))))


def luma(color: RGB) -> float:
    return 0.2126 * color[0] + 0.7152 * color[1] + 0.0722 * color[2]


def color_dist_sq(a: RGB, b: RGB) -> int:
    # Redmean-weighted squared distance tracks perceptual hue better than plain Euclidean RGB.
    rmean = (a[0] + b[0]) >> 1
    dr = a[0] - b[0]
    dg = a[1] - b[1]
    db = a[2] - b[2]
    return (((512 + rmean) * dr * dr) >> 8) + 4 * dg * dg + (((767 - rmean) * db * db) >> 8)


def detect_console_cell_size(vconsole_path: Path = Path("/etc/vconsole.conf")) -> tuple[int, int]:
    """Infer Linux VT glyph (width, height) in pixels from FONT= in vconsole.conf."""
    font = ""
    try:
        for raw_line in vconsole_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("FONT="):
                font = line.split("=", 1)[1].strip().strip("\"'")
                break
    except OSError:
        return (8, 16)

    if not font:
        return (8, 16)

    # Common console font suffixes: sun32 / ter-v32n / ter-124b / Lat2-Terminus16, etc.
    match = re.search(r"(?:^|[-_a-zA-Z])(32|28|24|22|20|18|16|14|12|8)(?:[a-zA-Z]*)$", font)
    if not match:
        return (8, 16)

    height = int(match.group(1))
    width = max(6, height // 2)
    return (width, height)


def detect_tty_grid(
    fb_size_path: Path = Path("/sys/class/graphics/fb0/virtual_size"),
    vconsole_path: Path = Path("/etc/vconsole.conf"),
) -> tuple[int, int, tuple[int, int]]:
    """Detect TTY (cols, rows, (cell_w, cell_h)) for the primary framebuffer console."""
    cell_w, cell_h = detect_console_cell_size(vconsole_path)
    try:
        raw = fb_size_path.read_text(encoding="utf-8").strip()
        fb_w, fb_h = (int(part) for part in raw.split(",", 1))
        if fb_w > 0 and fb_h > 0:
            cols = max(40, fb_w // cell_w)
            rows = max(20, fb_h // cell_h)
            return (cols, rows, (cell_w, cell_h))
    except (OSError, ValueError):
        pass

    return (160, 50, (cell_w, cell_h))


def load_cropped_rgb(
    image_path: Path,
    cols: int,
    rows: int,
    cell_size: tuple[int, int],
) -> list[list[RGB]]:
    """Center-crop image to match terminal physical aspect ratio and scale to (cols, rows)."""
    pixbuf = GdkPixbuf.Pixbuf.new_from_file(str(image_path))
    oriented = pixbuf.apply_embedded_orientation()
    if oriented is not None:
        pixbuf = oriented

    src_w = pixbuf.get_width()
    src_h = pixbuf.get_height()
    if src_w <= 0 or src_h <= 0:
        raise ValueError(f"Invalid image dimensions: {src_w}x{src_h}")

    cell_w, cell_h = cell_size
    target_aspect = (cols * cell_w) / (rows * cell_h)
    src_aspect = src_w / src_h

    if src_aspect > target_aspect:
        crop_h = src_h
        crop_w = max(1, int(round(src_h * target_aspect)))
        crop_x = (src_w - crop_w) // 2
        crop_y = 0
    else:
        crop_w = src_w
        crop_h = max(1, int(round(src_w / target_aspect)))
        crop_x = 0
        crop_y = (src_h - crop_h) // 2

    cropped = pixbuf.new_subpixbuf(crop_x, crop_y, crop_w, crop_h)
    scaled = cropped.scale_simple(cols, rows, GdkPixbuf.InterpType.BILINEAR)
    if scaled is None:
        raise RuntimeError("Failed to scale image")

    pixels = scaled.get_pixels()
    rowstride = scaled.get_rowstride()
    n_channels = scaled.get_n_channels()
    has_alpha = scaled.get_has_alpha()

    grid: list[list[RGB]] = []
    for y in range(rows):
        row_offset = y * rowstride
        row: list[RGB] = []
        for x in range(cols):
            idx = row_offset + x * n_channels
            r = pixels[idx]
            g = pixels[idx + 1]
            b = pixels[idx + 2]
            if has_alpha and n_channels >= 4:
                a = pixels[idx + 3]
                if a < 255:
                    r = (r * a) // 255
                    g = (g * a) // 255
                    b = (b * a) // 255
            row.append((r, g, b))
        grid.append(row)
    return grid


def extract_palette(grid: list[list[RGB]]) -> list[RGB]:
    """Build a 16-color Linux VT palette combining UI-safe anchors and 11 wallpaper clusters."""
    rows = len(grid)
    cols = len(grid[0])
    step_y = max(1, rows // 48)
    step_x = max(1, cols // 64)
    samples: list[RGB] = [
        grid[y][x]
        for y in range(0, rows, step_y)
        for x in range(0, cols, step_x)
    ]

    # Slot 0: darkened average of the darkest 15% of pixels so background harmonizes without washing out UI.
    sorted_by_luma = sorted(samples, key=luma)
    dark_count = max(1, len(sorted_by_luma) // 7)
    dark_slice = sorted_by_luma[:dark_count]
    bg_r = sum(c[0] for c in dark_slice) / dark_count
    bg_g = sum(c[1] for c in dark_slice) / dark_count
    bg_b = sum(c[2] for c in dark_slice) / dark_count
    bg_luma = luma((int(bg_r), int(bg_g), int(bg_b)))
    if bg_luma > 22.0:
        scale = 22.0 / bg_luma
        bg_r, bg_g, bg_b = bg_r * scale, bg_g * scale, bg_b * scale
    bg_color: RGB = (clamp_byte(bg_r), clamp_byte(bg_g), clamp_byte(bg_b))

    # Slot 8: muted border color gently tinted toward the wallpaper's average chromatic tone.
    avg_r = sum(c[0] for c in samples) / len(samples)
    avg_g = sum(c[1] for c in samples) / len(samples)
    avg_b = sum(c[2] for c in samples) / len(samples)
    border_color: RGB = (
        clamp_byte(0.65 * 136 + 0.35 * avg_r),
        clamp_byte(0.65 * 136 + 0.35 * avg_g),
        clamp_byte(0.65 * 136 + 0.35 * avg_b),
    )

    fg_color: RGB = (232, 234, 240)
    error_color: RGB = (243, 108, 128)
    white_color: RGB = (252, 252, 255)

    anchors = [bg_color, fg_color, border_color, error_color, white_color]

    # Deterministic farthest-point seeding from anchors gives broad hue/luma coverage.
    k = len(LEARNED_SLOTS)
    centers: list[RGB] = []
    min_dists = [min(color_dist_sq(px, anchor) for anchor in anchors) for px in samples]
    for _ in range(k):
        best_idx = max(range(len(samples)), key=min_dists.__getitem__)
        chosen = samples[best_idx]
        centers.append(chosen)
        for i, px in enumerate(samples):
            d = color_dist_sq(px, chosen)
            if d < min_dists[i]:
                min_dists[i] = d

    # Refine the 11 learned clusters with k-means (anchors remain fixed participants).
    for _ in range(10):
        sums = [[0, 0, 0, 0] for _ in range(k)]
        for px in samples:
            best_c = -1
            best_d = min(color_dist_sq(px, anchor) for anchor in anchors)
            for ci, center in enumerate(centers):
                d = color_dist_sq(px, center)
                if d < best_d:
                    best_d = d
                    best_c = ci
            if best_c >= 0:
                acc = sums[best_c]
                acc[0] += px[0]
                acc[1] += px[1]
                acc[2] += px[2]
                acc[3] += 1

        changed = False
        for ci in range(k):
            count = sums[ci][3]
            if count > 0:
                updated = (
                    sums[ci][0] // count,
                    sums[ci][1] // count,
                    sums[ci][2] // count,
                )
                if updated != centers[ci]:
                    centers[ci] = updated
                    changed = True
        if not changed:
            break

    palette: list[RGB] = [(0, 0, 0)] * 16
    palette[0] = bg_color
    palette[7] = fg_color
    palette[8] = border_color
    palette[9] = error_color
    palette[15] = white_color
    for slot, color in zip(LEARNED_SLOTS, centers):
        palette[slot] = color
    return palette


def build_ascii_frame(
    grid: list[list[RGB]],
    palette: list[RGB],
) -> tuple[list[str], list[list[list[int]]], list[list[int]]]:
    """Map RGB grid to ASCII lines, Ly transposed colorMap[x][y], and ANSI index grid."""
    rows = len(grid)
    cols = len(grid[0])

    # Stretch luminance gently between the 5th and 98th percentiles so dark wallpapers stay detailed.
    lumas = sorted(luma(px) for row in grid for px in row)
    lo = lumas[int(len(lumas) * 0.05)]
    hi = lumas[min(len(lumas) - 1, int(len(lumas) * 0.98))]
    span = max(1.0, hi - lo)

    ramp_last = len(ASCII_RAMP) - 1
    contents: list[str] = []
    ansi_grid: list[list[int]] = []
    # DurFile.zig indexes colorMap as colorMap[x][y] = [fg, bg].
    color_map: list[list[list[int]]] = [[[0, 0] for _ in range(rows)] for _ in range(cols)]

    for y in range(rows):
        chars: list[str] = []
        ansi_row: list[int] = []
        row = grid[y]
        for x in range(cols):
            px = row[x]
            best_idx = 0
            best_d = color_dist_sq(px, palette[0])
            for idx in range(1, 16):
                d = color_dist_sq(px, palette[idx])
                if d < best_d:
                    best_d = d
                    best_idx = idx

            norm = (luma(px) - lo) / span
            if norm <= 0.02 or best_idx == 0:
                chars.append(" ")
                ansi_row.append(0)
                color_map[x][y] = [ANSI_TO_DUR_FG[0], 0]
            else:
                curved = math.pow(min(1.0, norm), 0.78)
                ramp_idx = max(1, min(ramp_last, int(round(curved * ramp_last))))
                chars.append(ASCII_RAMP[ramp_idx])
                ansi_row.append(best_idx)
                # bg=0 maps via DurFile.zig's color_map_1 + 1 quirk to table[1] -> ANSI 0 (slot 0).
                color_map[x][y] = [ANSI_TO_DUR_FG[best_idx], 0]

        contents.append("".join(chars))
        ansi_grid.append(ansi_row)

    return contents, color_map, ansi_grid


def build_dur_payload(
    cols: int,
    rows: int,
    contents: list[str],
    color_map: list[list[list[int]]],
) -> dict:
    return {
        "DurMovie": {
            "formatVersion": 7,
            "colorFormat": "16",
            "encoding": "utf-8",
            # Ly v1.4.1 DurFile.zig requires framerate to be a JSON float > 0.0 (uses x.float & 1000 / framerate).
            "framerate": 1.0,
            "columns": cols,
            "lines": rows,
            "frames": [
                {
                    "frameNumber": 1,
                    "delay": 0.0,
                    "contents": contents,
                    "colorMap": color_map,
                }
            ],
        }
    }


def atomic_write_bytes(target: Path, data: bytes, mode: int = 0o644) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def format_palette_text(palette: list[RGB]) -> str:
    return "".join(f"{r:02x}{g:02x}{b:02x}\n" for r, g, b in palette)


def render_terminal_preview(
    contents: list[str],
    ansi_grid: list[list[int]],
    palette: list[RGB],
) -> None:
    bg_r, bg_g, bg_b = palette[0]
    bg_seq = f"\x1b[48;2;{bg_r};{bg_g};{bg_b}m"
    reset = "\x1b[0m"
    out: list[str] = []
    for row_chars, row_idx in zip(contents, ansi_grid):
        parts = [bg_seq]
        prev_idx = -1
        for ch, idx in zip(row_chars, row_idx):
            if idx != prev_idx:
                r, g, b = palette[idx]
                parts.append(f"\x1b[38;2;{r};{g};{b}m")
                prev_idx = idx
            parts.append(ch)
        parts.append(reset)
        out.append("".join(parts))
    sys.stdout.write("\n".join(out) + "\n")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a 16-color ASCII .dur background and VT palette for Ly."
    )
    parser.add_argument(
        "image",
        nargs="?",
        type=Path,
        default=DEFAULT_WALLPAPER,
        help=f"Source wallpaper image (default: {DEFAULT_WALLPAPER})",
    )
    parser.add_argument("--dur-out", type=Path, default=DEFAULT_DUR_PATH, help="Output .dur file path")
    parser.add_argument(
        "--palette-out",
        type=Path,
        default=DEFAULT_PALETTE_PATH,
        help="Output 16-color hex palette file path",
    )
    parser.add_argument("--cols", type=int, default=None, help="Override ASCII grid width in columns")
    parser.add_argument("--rows", type=int, default=None, help="Override ASCII grid height in rows")
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Render a preview in the current terminal instead of writing output files",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    image_path = args.image.resolve()
    if not image_path.is_file():
        print(f"Wallpaper image not found: {args.image}", file=sys.stderr)
        return 1

    if args.preview and args.cols is None and args.rows is None:
        term_size = shutil.get_terminal_size((120, 40))
        cols = max(20, term_size.columns)
        rows = max(10, term_size.lines - 2)
        cell_size = (8, 16)
    else:
        detected_cols, detected_rows, cell_size = detect_tty_grid()
        cols = args.cols if args.cols is not None else detected_cols
        rows = args.rows if args.rows is not None else detected_rows

    if cols <= 0 or rows <= 0:
        print(f"Invalid grid dimensions: {cols}x{rows}", file=sys.stderr)
        return 2

    grid = load_cropped_rgb(image_path, cols, rows, cell_size)
    palette = extract_palette(grid)
    contents, color_map, ansi_grid = build_ascii_frame(grid, palette)

    if args.preview:
        render_terminal_preview(contents, ansi_grid, palette)
        return 0

    payload = build_dur_payload(cols, rows, contents, color_map)
    raw_json = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    compressed = gzip.compress(raw_json, compresslevel=6)

    atomic_write_bytes(args.dur_out, compressed, mode=0o644)
    atomic_write_bytes(args.palette_out, format_palette_text(palette).encode("utf-8"), mode=0o644)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
