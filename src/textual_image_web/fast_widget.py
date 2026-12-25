"""Fast image widget for Textual using img2sixel.

Renders images in Textual apps via sixel graphics at ~40ms per frame
(vs ~85ms for textual-image's pure-Python encoder).

Architecture
~~~~~~~~~~~~
Positions sixel data at the widget's visible region using ANSI cursor
save/restore (DECSC/DECRC) and CUP positioning, emitted as a single
Segment on the first Strip.  Remaining strips are empty placeholders.

Caching: sixel data is cached by (image_id, crop, content_size, cell_size)
so repeated renders of the same view are free.

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""
from __future__ import annotations

import logging
import math
import os
import struct
import subprocess
import sys
from typing import NamedTuple, Optional

from PIL import Image as PILImage
from rich.segment import ControlType, Segment
from rich.style import Style
from textual.dom import NoScreen
from textual.geometry import Region, Size
from textual.strip import Strip
from textual.widget import Widget

from textual_image_web.fast_sixel import encode_sixel

logger = logging.getLogger(__name__)

_NULL_STYLE = Style()

# ANSI escape sequences for cursor positioning
_DECSC = "\x1b7"    # Save cursor position
_DECRC = "\x1b8"    # Restore cursor position
_CUP = "\x1b[{};{}H"  # Cursor Position (row;col), 1-based


# ── Cell size detection ──────────────────────────────────────────────────
# Cached terminal cell size (pixels per character cell).

class CellSize(NamedTuple):
    width: int
    height: int


def _get_cell_size() -> CellSize:
    """Get terminal cell size in pixels via TIOCGWINSZ ioctl.

    Falls back to VT340 defaults (10x20) if ioctl is unavailable
    (e.g. piped stdout, non-POSIX, or terminal doesn't report pixel size).
    Cached after first successful call.
    """
    if hasattr(_get_cell_size, "_cached"):
        return _get_cell_size._cached

    w, h, known = 10, 20, False  # VT340 defaults
    try:
        import fcntl
        import termios
        data = fcntl.ioctl(sys.stdout.fileno(), termios.TIOCGWINSZ, bytes(8))
        rows, cols, xpix, ypix = struct.unpack("HHHH", data)
        if xpix > 0 and ypix > 0 and rows > 0 and cols > 0:
            w = xpix // cols
            h = ypix // rows
            known = True
    except Exception:
        pass

    if not known and os.environ.get("TMUX"):       # tmux does not always pass the pixel size on to its windows
        try:
            out = subprocess.run(["tmux", "display-message", "-p", "#{client_cell_width} #{client_cell_height}"],
                                 capture_output=True, text=True, timeout=2).stdout.split()
            if len(out) == 2 and int(out[0]) > 0 and int(out[1]) > 0:
                w, h, known = int(out[0]), int(out[1]), True
        except (OSError, ValueError, subprocess.SubprocessError):
            pass

    result = CellSize(w, h)
    if known:                                       # never remember a guess
        _get_cell_size._cached = result
    return result


# ── Cache ────────────────────────────────────────────────────────────────

class _CacheKey(NamedTuple):
    image_id: int       # id() of the PIL Image object
    crop: Region
    content_size: Size
    cell_size: CellSize


class _CacheEntry(NamedTuple):
    key: _CacheKey
    sixel_data: str


# ── Widget ───────────────────────────────────────────────────────────────

class FastImageWidget(Widget):
    """Fast image widget using img2sixel for sixel encoding.

    Usage::

        from textual_image_web.fast_widget import FastImageWidget
        from PIL import Image

        img = Image.open("photo.png")
        widget = FastImageWidget(img, id="my-image")

        # Update later:
        widget.image = new_pil_image

    The widget accepts PIL Images directly.  For numpy arrays or file paths,
    convert to PIL first (see textual_image_web.conversion.to_pil_image).
    """

    DEFAULT_CSS = """
    FastImageWidget {
        width: 100%;
        height: 100%;
    }
    """

    def __init__(
        self,
        image: Optional[PILImage.Image] = None,
        *,
        id: Optional[str] = None,
        classes: Optional[str] = None,
    ) -> None:
        super().__init__(id=id, classes=classes)
        self._image: Optional[PILImage.Image] = image
        self._cache: Optional[_CacheEntry] = None

    @property
    def image(self) -> Optional[PILImage.Image]:
        return self._image

    @image.setter
    def image(self, value: Optional[PILImage.Image]) -> None:
        self._image = value
        self._cache = None  # invalidate cache
        self.refresh()

    def render_lines(self, crop: Region) -> list[Strip]:
        """Render sixel data into Textual's strip system."""
        try:
            if not self._image or not self.screen.is_active:
                return []
        except NoScreen:
            return []

        cell = _get_cell_size()

        # Check cache
        key = _CacheKey(id(self._image), crop, self.content_size, cell)
        if self._cache and self._cache.key == key:
            sixel_data = self._cache.sixel_data
        else:
            # Scale image to fit the widget's content area (in pixels)
            target_w = self.content_size.width * cell.width
            target_h = self.content_size.height * cell.height

            if target_w <= 0 or target_h <= 0:
                return []

            # Sixel comes in bands of 6 pixels, and tmux rounds an image up to whole rows and fills the rest with the image's
            # colour 0. A height that is a multiple of both leaves nothing to fill.
            step = math.lcm(6, cell.height) if os.environ.get("TMUX") else cell.height
            target_h = target_h // step * step or target_h

            img = self._image

            # Resize if needed (fit within target, preserve aspect)
            scale = min(target_w / max(img.width, 1),
                        target_h / max(img.height, 1))
            if scale < 0.95 or scale > 1.05:
                new_w = max(1, int(img.width * scale))
                new_h = max(1, int(img.height * scale))
                img = img.resize((new_w, new_h), PILImage.LANCZOS)

            # Crop to visible region (for scrolled/partial views)
            px_left = crop.x * cell.width
            px_top = crop.y * cell.height
            px_right = crop.right * cell.width
            px_bottom = crop.bottom * cell.height

            if (px_left > 0 or px_top > 0
                    or px_right < img.width or px_bottom < img.height):
                img = img.crop((
                    max(0, px_left),
                    max(0, px_top),
                    min(img.width, px_right),
                    min(img.height, px_bottom),
                ))

            full = (-(-img.width // cell.width) * cell.width, min(-(-img.height // step) * step, max(target_h, img.height)))
            if img.size != full:
                canvas = PILImage.new("RGB", full, self.background_colors[1].rgb)
                canvas.paste(img, (0, 0), img if img.mode == "RGBA" else None)
                img = canvas

            sixel_data = encode_sixel(img, width=img.width)
            self._cache = _CacheEntry(key, sixel_data)

        # Position sixel at widget's visible area using ANSI CUP sequences.
        # Two cursor moves bracket the sixel data: one to the widget origin
        # (where sixel rendering begins) and one to the widget's bottom-right
        # (so Textual's cursor tracking stays correct after our output).
        vis = self.screen.find_widget(self).visible_region
        move_to_origin = _CUP.format(vis.y + 1, vis.x + 1)
        move_to_end = _CUP.format(vis.bottom, vis.right + 1)

        strips = [Strip([])] * (crop.height - 1)
        strips.append(Strip([
            Segment(move_to_origin, _NULL_STYLE),
            Segment(sixel_data, _NULL_STYLE, ((ControlType.CURSOR_FORWARD, 0),)),
            Segment(move_to_end, _NULL_STYLE),
        ], cell_length=crop.width))
        return strips
