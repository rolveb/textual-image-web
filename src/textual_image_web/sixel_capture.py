"""Sixel capture, decoding, and comparison for testing image rendering.

Extracts sixel sequences from terminal output byte streams, decodes them
back to PIL images, and compares against reference images.  Designed for
CI/CD testing — assert that a Textual app renders the *correct* image,
not just valid sixel structure.

@version 0.3.0
@verified 2026-03-31
@author Rolv Erlend Bredesen

Usage
~~~~~
    from textual_image_web.sixel_capture import SixelCapture, capture_app_output

    # Structural check
    output = capture_app_output(["python", "my_app.py"], timeout=5.0)
    capture = SixelCapture(output)
    assert capture.count >= 1
    assert capture.min_certainty >= 0.85

    # Pixel-level comparison
    from PIL import Image
    reference = Image.open("expected.png")
    decoded = capture.to_images()[0]
    score = capture.compare(reference)       # SSIM-like score, 1.0 = identical
    assert score > 0.95

    # Or compare all sequences at once
    assert capture.compare(reference, index=0) > 0.95

Validation certainty weights
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
    0.25  valid start (ESC P)
    0.20  mode indicator ('q' in first 10 bytes)
    0.15  raster attributes ('"' present)
    0.15  color definition ('#' present)
    0.25  valid end (ESC \\ or ST)
    ----
    1.00  perfect sixel sequence
"""
from __future__ import annotations

import math
import os
import re
import select
import subprocess
from pathlib import Path
from typing import Optional

import numpy as np
from PIL import Image


# Sixel DCS delimiters
_START = bytes([0x1B, 0x50])       # ESC P
_END_ESC = bytes([0x1B, 0x5C])    # ESC backslash
_END_C1 = 0x9C                     # ST (C1 control)


class SixelCapture:
    """Extract, decode, and compare sixel sequences from a byte stream.

    Parameters
    ----------
    stream : bytes
        Raw terminal output that may contain sixel sequences.
    """

    def __init__(self, stream: bytes):
        self.stream = stream
        self._sequences: Optional[list[bytes]] = None
        self._images: Optional[list[Image.Image]] = None

    def _extract(self) -> list[bytes]:
        if self._sequences is not None:
            return self._sequences

        sequences = []
        data = self.stream
        i = 0

        while i + 1 < len(data):
            # Look for ESC P
            if data[i] == 0x1B and data[i + 1] == 0x50:
                # Scan for terminator
                end = None
                j = i + 2
                while j < len(data):
                    if data[j] == _END_C1:
                        end = j + 1
                        break
                    if j + 1 < len(data) and data[j] == 0x1B and data[j + 1] == 0x5C:
                        end = j + 2
                        break
                    j += 1

                if end is not None:
                    sequences.append(data[i:end])
                    i = end
                    continue
            i += 1

        self._sequences = sequences
        return sequences

    @property
    def count(self) -> int:
        """Number of sixel sequences found."""
        return len(self._extract())

    @property
    def sequences(self) -> list[bytes]:
        """All extracted sixel sequences."""
        return list(self._extract())

    @property
    def min_certainty(self) -> float:
        """Minimum validation certainty across all sequences.

        Returns 0.0 if no sequences found.
        """
        seqs = self._extract()
        if not seqs:
            return 0.0
        return min(validate_sixel(s) for s in seqs)

    def to_images(self) -> list[Image.Image]:
        """Decode all sixel sequences back to PIL Images.

        Returns a list of PIL Images, one per extracted sixel sequence.
        Raises ValueError if a sequence cannot be decoded.
        """
        if self._images is not None:
            return list(self._images)

        images = []
        for seq in self._extract():
            images.append(decode_sixel(seq))
        self._images = images
        return list(images)

    def compare(
        self,
        reference: Image.Image,
        index: int = 0,
        method: str = "psnr",
    ) -> float:
        """Compare a decoded sixel image against a reference.

        Parameters
        ----------
        reference : PIL.Image.Image
            The expected image.
        index : int
            Which sixel sequence to compare (default: first).
        method : str
            Comparison method: "psnr", "mae", or "pixel_match".
              - "psnr": Peak signal-to-noise ratio in dB.
                        Returns inf for identical, >30 is very good.
              - "mae": Mean absolute error per channel (0–255 scale).
                        Returns 0.0 for identical.
              - "pixel_match": Fraction of pixels within tolerance.
                        Returns 1.0 for identical.

        Returns
        -------
        float
            Similarity score (interpretation depends on method).
        """
        images = self.to_images()
        if index >= len(images):
            raise IndexError(f"Only {len(images)} sequences, requested index {index}")

        decoded = images[index]
        return compare_images(decoded, reference, method=method)

    def save(self, output_dir: str | Path) -> list[Path]:
        """Save each extracted sequence as a raw file."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        saved = []
        for i, seq in enumerate(self._extract()):
            p = out / f"sixel_{i:03d}.raw"
            p.write_bytes(seq)
            saved.append(p)
        return saved

    def save_images(self, output_dir: str | Path) -> list[Path]:
        """Decode and save each sequence as a PNG file."""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        saved = []
        for i, img in enumerate(self.to_images()):
            p = out / f"sixel_{i:03d}.png"
            img.save(p, "PNG")
            saved.append(p)
        return saved


# ── Sixel decoder ───────────────────────────────────────────────────────

def decode_sixel(data: bytes) -> Image.Image:
    """Decode a sixel byte sequence back to a PIL Image.

    Parses the DCS sixel protocol:
    - Raster attributes ("Pan;Pad;Ph;Pv) for declared image size
    - Color definitions (#Pc;Pu;Px;Py;Pz) building a palette
    - Sixel characters (0x3F–0x7E) each encoding 6 vertical pixels
    - Repeat introducer (!count<char>)
    - Graphics newline (-) advances Y by 6 pixels
    - Graphics carriage return ($) resets X to 0

    Parameters
    ----------
    data : bytes
        Complete sixel sequence including DCS start and ST terminator.

    Returns
    -------
    PIL.Image.Image
        Decoded RGB image.
    """
    # Strip DCS header and ST terminator to get the body
    body = _strip_dcs(data)

    # Parse raster attributes for declared size
    declared_w, declared_h = 0, 0
    raster_match = re.match(rb'"(\d+);(\d+);(\d+);(\d+)', body)
    if raster_match:
        declared_w = int(raster_match.group(3))
        declared_h = int(raster_match.group(4))
        body = body[raster_match.end():]

    # First pass: determine actual image dimensions
    # (we need this because not all sixel streams declare raster attributes)
    palette: dict[int, tuple[int, int, int]] = {}
    max_x, max_y = 0, 0
    x, y = 0, 0

    i = 0
    while i < len(body):
        ch = body[i]

        if ch == ord("#"):
            # Color definition or selection
            i, pc, color = _parse_color(body, i + 1)
            if color is not None:
                palette[pc] = color
        elif ch == ord("!"):
            # Repeat introducer
            i, count, sixel_ch = _parse_repeat(body, i + 1)
            if sixel_ch is not None:
                x += count
                max_x = max(max_x, x)
                max_y = max(max_y, y + 6)
        elif ch == ord("-"):
            # Graphics new line
            y += 6
            x = 0
            i += 1
        elif ch == ord("$"):
            # Graphics carriage return
            x = 0
            i += 1
        elif 0x3F <= ch <= 0x7E:
            # Sixel data character
            x += 1
            max_x = max(max_x, x)
            max_y = max(max_y, y + 6)
            i += 1
        else:
            i += 1

    width = declared_w if declared_w > 0 else max_x
    height = declared_h if declared_h > 0 else max_y

    if width <= 0 or height <= 0:
        return Image.new("RGB", (1, 1), (0, 0, 0))

    # Second pass: render pixels
    pixels = np.zeros((height, width, 3), dtype=np.uint8)
    current_color = (0, 0, 0)
    x, y = 0, 0

    # Re-parse body (skip raster attributes)
    body2 = _strip_dcs(data)
    raster_match2 = re.match(rb'"(\d+);(\d+);(\d+);(\d+)', body2)
    if raster_match2:
        body2 = body2[raster_match2.end():]

    i = 0
    while i < len(body2):
        ch = body2[i]

        if ch == ord("#"):
            i, pc, color = _parse_color(body2, i + 1)
            if color is not None:
                palette[pc] = color
            current_color = palette.get(pc, (0, 0, 0))
        elif ch == ord("!"):
            i, count, sixel_ch = _parse_repeat(body2, i + 1)
            if sixel_ch is not None:
                bits = sixel_ch - 0x3F
                _draw_sixel(pixels, x, y, bits, count, current_color, width, height)
                x += count
        elif ch == ord("-"):
            y += 6
            x = 0
            i += 1
        elif ch == ord("$"):
            x = 0
            i += 1
        elif 0x3F <= ch <= 0x7E:
            bits = ch - 0x3F
            _draw_sixel(pixels, x, y, bits, 1, current_color, width, height)
            x += 1
            i += 1
        else:
            i += 1

    return Image.fromarray(pixels, mode="RGB")


def _strip_dcs(data: bytes) -> bytes:
    """Strip DCS header (ESC P ... q) and ST terminator."""
    # Find 'q' after DCS introducer
    start = 0
    if len(data) >= 2 and data[0] == 0x1B and data[1] == 0x50:
        start = 2
    # Skip parameters before 'q'
    while start < len(data) and data[start] != ord("q"):
        start += 1
    if start < len(data):
        start += 1  # skip 'q' itself

    # Strip terminator
    end = len(data)
    if end >= 2 and data[-2] == 0x1B and data[-1] == 0x5C:
        end -= 2
    elif end >= 1 and data[-1] == 0x9C:
        end -= 1

    return data[start:end]


def _parse_color(body: bytes, i: int) -> tuple[int, int, Optional[tuple[int, int, int]]]:
    """Parse a color definition or selection starting at position i.

    Returns (new_position, palette_index, color_or_None).
    If only a palette index (selection), color is None.
    """
    # Read palette index
    num_str = bytearray()
    while i < len(body) and body[i] in b"0123456789":
        num_str.append(body[i])
        i += 1

    pc = int(num_str) if num_str else 0

    # Check if this is a definition (has ;Pu;Px;Py;Pz)
    if i < len(body) and body[i] == ord(";"):
        parts = [pc]
        while i < len(body) and body[i] == ord(";"):
            i += 1  # skip ;
            num = bytearray()
            while i < len(body) and body[i] in b"0123456789":
                num.append(body[i])
                i += 1
            parts.append(int(num) if num else 0)

        if len(parts) >= 5:
            pu, px, py, pz = parts[1], parts[2], parts[3], parts[4]
            if pu == 2:
                # RGB percentages (0–100) → (0–255)
                r = min(255, px * 255 // 100)
                g = min(255, py * 255 // 100)
                b = min(255, pz * 255 // 100)
                return i, pc, (r, g, b)
            elif pu == 1:
                # HLS: convert to RGB
                return i, pc, _hls_to_rgb(px, py, pz)

    return i, pc, None


def _hls_to_rgb(h: int, l: int, s: int) -> tuple[int, int, int]:
    """Convert HLS (sixel convention) to RGB. H=0–360, L,S=0–100."""
    import colorsys
    r, g, b = colorsys.hls_to_rgb(h / 360.0, l / 100.0, s / 100.0)
    return (int(r * 255), int(g * 255), int(b * 255))


def _parse_repeat(body: bytes, i: int) -> tuple[int, int, Optional[int]]:
    """Parse repeat introducer !count<sixel_char>.

    Returns (new_position, count, sixel_char_or_None).
    """
    num = bytearray()
    while i < len(body) and body[i] in b"0123456789":
        num.append(body[i])
        i += 1

    count = int(num) if num else 1

    if i < len(body) and 0x3F <= body[i] <= 0x7E:
        ch = body[i]
        return i + 1, count, ch
    return i, count, None


def _draw_sixel(
    pixels: np.ndarray,
    x: int, y: int,
    bits: int,
    count: int,
    color: tuple[int, int, int],
    width: int, height: int,
) -> None:
    """Draw a sixel column (6 vertical pixels) into the pixel array."""
    for dx in range(count):
        px = x + dx
        if px >= width:
            break
        for bit in range(6):
            if bits & (1 << bit):
                py = y + bit
                if py < height:
                    pixels[py, px] = color


# ── Image comparison ────────────────────────────────────────────────────

def compare_images(
    decoded: Image.Image,
    reference: Image.Image,
    method: str = "psnr",
    tolerance: int = 8,
) -> float:
    """Compare two images, even if they have different sizes.

    When sizes differ, both images are resized to the smaller of the two
    dimensions (downscale only) so that no information is fabricated by
    upscaling.  This lets you compare e.g. a 640x480 render against a
    320x240 terminal capture and still get a meaningful score.

    Parameters
    ----------
    decoded : PIL.Image.Image
        The decoded (from sixel) image.
    reference : PIL.Image.Image
        The expected image.
    method : str
        "psnr": Peak signal-to-noise ratio (dB). inf=identical, >30=very good.
        "mae": Mean absolute error per channel (0–255). 0=identical.
        "pixel_match": Fraction of pixels within tolerance. 1.0=identical.
    tolerance : int
        Per-channel tolerance for pixel_match (default 8, accounts for
        sixel palette quantization).

    Returns
    -------
    float
        Similarity score.
    """
    # Normalize to common size: use the smaller dimension on each axis
    # so we only ever downscale (no fabricated detail from upscaling).
    tw = min(decoded.width, reference.width)
    th = min(decoded.height, reference.height)
    if decoded.size != (tw, th):
        decoded = decoded.resize((tw, th), Image.LANCZOS)
    if reference.size != (tw, th):
        reference = reference.resize((tw, th), Image.LANCZOS)

    # Convert both to RGB numpy arrays
    a = np.asarray(decoded.convert("RGB"), dtype=np.float64)
    b = np.asarray(reference.convert("RGB"), dtype=np.float64)

    if method == "psnr":
        mse = np.mean((a - b) ** 2)
        if mse == 0:
            return float("inf")
        return 10.0 * math.log10(255.0 ** 2 / mse)

    elif method == "mae":
        return float(np.mean(np.abs(a - b)))

    elif method == "pixel_match":
        diff = np.abs(a - b)
        within = np.all(diff <= tolerance, axis=-1)  # all channels within tolerance
        return float(np.mean(within))

    else:
        raise ValueError(f"Unknown method: {method!r}")


# ── Structural validation ───────────────────────────────────────────────

def validate_sixel(data: bytes) -> float:
    """Validate a single sixel sequence. Returns certainty in [0, 1].

    Weights: start=0.25, mode=0.20, raster=0.15, color=0.15, end=0.25.
    """
    score = 0.0
    if len(data) >= 2 and data[0] == 0x1B and data[1] == 0x50:
        score += 0.25
    if b"q" in data[:10]:
        score += 0.20
    if b'"' in data:
        score += 0.15
    if b"#" in data:
        score += 0.15
    if len(data) >= 2 and (
        (data[-2] == 0x1B and data[-1] == 0x5C) or data[-1] == _END_C1
    ):
        score += 0.25
    return score


# ── PTY capture ─────────────────────────────────────────────────────────

def capture_app_output(
    cmd: list[str],
    timeout: float = 10.0,
    env: Optional[dict] = None,
) -> bytes:
    """Run a command in a PTY and capture all output including sixel.

    Parameters
    ----------
    cmd : list[str]
        Command and arguments (e.g. ["python", "app.py"]).
    timeout : float
        Maximum seconds to wait.
    env : dict, optional
        Environment variables (merged with os.environ).

    Returns
    -------
    bytes
        All output from the PTY (may contain sixel sequences).
    """
    import pty

    run_env = dict(os.environ)
    if env:
        run_env.update(env)

    master, slave = pty.openpty()
    proc = subprocess.Popen(
        cmd,
        stdin=slave,
        stdout=slave,
        stderr=slave,
        close_fds=True,
        env=run_env,
    )
    os.close(slave)

    output = b""
    import time
    t0 = time.monotonic()

    while True:
        ready, _, _ = select.select([master], [], [], 0.1)
        if ready:
            try:
                chunk = os.read(master, 65536)
                if not chunk:
                    break
                output += chunk
            except OSError:
                break

        if proc.poll() is not None:
            # Drain remaining output
            while True:
                ready, _, _ = select.select([master], [], [], 0.05)
                if not ready:
                    break
                try:
                    chunk = os.read(master, 65536)
                    if not chunk:
                        break
                    output += chunk
                except OSError:
                    break
            break

        if time.monotonic() - t0 > timeout:
            proc.terminate()
            break

    os.close(master)
    proc.wait()
    return output
