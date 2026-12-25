"""Fast sixel encoding via img2sixel subprocess.

Encodes PIL images as sixel escape sequences using the img2sixel binary
from libsixel. This is ~2.2x faster than pure-Python encoders for typical
512x384 images (~38ms vs ~82ms).

Requires: apt install libsixel-bin  (or: brew install libsixel)

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""
from __future__ import annotations

import io
import shutil
import subprocess
from typing import Optional

from PIL import Image as PILImage

# Check img2sixel availability once at import time
_IMG2SIXEL = shutil.which("img2sixel")


def encode_sixel(image: PILImage.Image, width: Optional[int] = None) -> str:
    """Encode a PIL Image as sixel data via img2sixel.

    Parameters
    ----------
    image : PIL.Image.Image
        Image to encode. Any mode (RGB, RGBA, P, L) is accepted.
    width : int, optional
        Target width in pixels. If None, uses the image's native width.

    Returns
    -------
    str
        Sixel escape sequence string (DCS ... ST).

    Raises
    ------
    RuntimeError
        If img2sixel is not installed.
    """
    if not _IMG2SIXEL:
        raise RuntimeError(
            "img2sixel not found. Install libsixel: "
            "apt install libsixel-bin (Linux) or brew install libsixel (macOS)"
        )

    buf = io.BytesIO()
    # Use BMP for non-alpha images (no compression overhead).
    # PNG for RGBA (BMP doesn't support transparency well).
    if image.mode == "RGBA":
        image.save(buf, format="PNG", optimize=False)
    else:
        rgb = image.convert("RGB") if image.mode != "RGB" else image
        rgb.save(buf, format="BMP")

    cmd = [_IMG2SIXEL]
    if width:
        cmd.extend(["-w", str(width)])
    cmd.append("-")

    proc = subprocess.run(
        cmd,
        input=buf.getvalue(),
        capture_output=True,
    )
    return proc.stdout.decode("latin-1")


def is_available() -> bool:
    """Check if img2sixel is available on this system."""
    return _IMG2SIXEL is not None
