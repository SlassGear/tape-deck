#!/usr/bin/env python3
"""Generate crisp integer nearest-neighbor desktop icons for SG-03 Tape Deck.

Strictly scales authoritative pixel sources (`sg-03-cart-{16,32,64}.png`) using
exact integer multiples with `PIL.Image.Resampling.NEAREST` (never bilinear /
bicubic / Lanczos) and writes a pixel-exact multi-size `icon.ico` (PNG frames).
"""

from __future__ import annotations

import io
import struct
from pathlib import Path
from PIL import Image

BRANDING_DIR = Path(__file__).resolve().parent
REPO_DIR = BRANDING_DIR.parents[1]
SOURCE_DIR = BRANDING_DIR / "source"
ICONS_DIR = BRANDING_DIR / "icons"
DOCS_ASSETS_DIR = REPO_DIR / "docs" / "assets"
UNIT_SOURCE = REPO_DIR / "desktop" / "ui" / "assets" / "sg-03-unit-64.png"
ICO_PATH = BRANDING_DIR / "icon.ico"

# (output_size, source_size) — every ratio is an exact integer (1x, 2x, 3x, 4x, 8x)
PNG_SPECS: list[tuple[int, int]] = [
    (16, 16),
    (32, 32),
    (48, 16),
    (64, 64),
    (128, 64),
    (256, 64),
    (512, 64),
]
ICO_SIZES = (16, 32, 48, 64, 128, 256)


def _encode_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _write_png_ico(frames: list[tuple[int, bytes]], dest: Path) -> None:
    """Write a standard Windows ICO container with lossless PNG image frames."""
    count = len(frames)
    header = struct.pack("<HHH", 0, 1, count)
    entries: list[bytes] = []
    offset = 6 + 16 * count
    for size, blob in frames:
        dim = 0 if size >= 256 else size
        entries.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset))
        offset += len(blob)
    dest.write_bytes(header + b"".join(entries) + b"".join(blob for _, blob in frames))


def build() -> None:
    sources: dict[int, Image.Image] = {}
    for src_size in (16, 32, 64):
        src_path = SOURCE_DIR / f"sg-03-cart-{src_size}.png"
        if not src_path.is_file():
            raise FileNotFoundError(f"Missing authoritative source: {src_path}")
        im = Image.open(src_path).convert("RGBA")
        if im.size != (src_size, src_size):
            raise ValueError(f"Expected {src_size}x{src_size} for {src_path}, got {im.size}")
        sources[src_size] = im

    ICONS_DIR.mkdir(parents=True, exist_ok=True)
    # Remove legacy non-integer icon size if present
    stale_24 = ICONS_DIR / "24x24.png"
    if stale_24.exists():
        stale_24.unlink()

    png_blobs: dict[int, bytes] = {}
    for out_size, src_size in PNG_SPECS:
        if out_size % src_size != 0:
            raise ValueError(f"Non-integer scale factor: {out_size} / {src_size}")
        src = sources[src_size]
        scaled = (
            src.copy()
            if out_size == src_size
            else src.resize((out_size, out_size), resample=Image.Resampling.NEAREST)
        )
        # Verify strictly binary alpha (zero soft antialiased halo)
        alpha_vals = set(scaled.getchannel("A").getdata())
        if not alpha_vals.issubset({0, 255}):
            raise ValueError(f"Non-binary alpha detected in {out_size}x{out_size}: {sorted(alpha_vals)[:10]}")
        blob = _encode_png(scaled)
        png_blobs[out_size] = blob
        (ICONS_DIR / f"{out_size}x{out_size}.png").write_bytes(blob)

    ico_frames = [(sz, png_blobs[sz]) for sz in ICO_SIZES]
    _write_png_ico(ico_frames, ICO_PATH)

    # Self-verify ICO frame count & exact pixel fidelity
    raw = ICO_PATH.read_bytes()
    _, ico_type, count = struct.unpack_from("<HHH", raw, 0)
    assert ico_type == 1 and count == len(ICO_SIZES), f"Bad ICO header: type={ico_type}, count={count}"
    for idx, expected_sz in enumerate(ICO_SIZES):
        w, h, _, _, _, _, nbytes, off = struct.unpack_from("<BBBBHHII", raw, 6 + idx * 16)
        actual_sz = 256 if w == 0 else w
        assert actual_sz == expected_sz and (256 if h == 0 else h) == expected_sz
        frame_bytes = raw[off : off + nbytes]
        assert frame_bytes == png_blobs[expected_sz], f"ICO frame {expected_sz} mismatch"

    # Also emit 4x integer nearest-neighbor 256x256 showcase sprites for README/docs
    DOCS_ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    (DOCS_ASSETS_DIR / "sg-03-cart-256.png").write_bytes(png_blobs[256])
    if UNIT_SOURCE.is_file():
        unit_im = Image.open(UNIT_SOURCE).convert("RGBA")
        if unit_im.size != (64, 64):
            raise ValueError(f"Expected 64x64 for {UNIT_SOURCE}, got {unit_im.size}")
        unit_4x = unit_im.resize((256, 256), resample=Image.Resampling.NEAREST)
        alpha_vals = set(unit_4x.getchannel("A").getdata())
        if not alpha_vals.issubset({0, 255}):
            raise ValueError(f"Non-binary alpha in unit 4x sprite: {sorted(alpha_vals)[:10]}")
        (DOCS_ASSETS_DIR / "sg-03-unit-256.png").write_bytes(_encode_png(unit_4x))

    print(
        f"Built {len(PNG_SPECS)} nearest-neighbor PNG icons in {ICONS_DIR}, "
        f"docs showcase sprites in {DOCS_ASSETS_DIR}, "
        f"and {len(ICO_SIZES)}-frame pixel-exact {ICO_PATH} ({ICO_PATH.stat().st_size} bytes)"
    )


if __name__ == "__main__":
    build()
