"""WebImageWidget for displaying images in Textual apps.

Automatically selects the best rendering method based on terminal capabilities.
In web mode (textual-serve), sends images via the meta channel as base64 PNGs
that are displayed as <img> overlays in the browser.

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Optional, Union

from textual.widget import Widget
from textual.widgets import Static
from textual.geometry import Region, Size
from PIL import Image

from textual_image_web.detection import (
    detect_terminal_capabilities,
    should_use_textual_image,
)
from textual_image_web.conversion import (
    to_pil_image,
    pil_to_base64,
    resize_for_display,
    ImageSource,
)

logger = logging.getLogger(__name__)


def _is_web_driver() -> bool:
    """Check if the current Textual app is using the WebDriver."""
    return os.environ.get("TEXTUAL_DRIVER", "").endswith("WebDriver") or \
           os.environ.get("TEXTUAL_WEB_MODE") == "1"


# textual-image asks the terminal what it can do when it is imported. That must happen before a Textual app runs, which reads the
# terminal's answers itself: an import inside the running app hangs or finds no graphics.
if not _is_web_driver() and sys.__stdout__ is not None and sys.__stdout__.isatty() and should_use_textual_image():
    try:
        import textual_image.widget  # noqa: F401
    except ImportError:
        pass


class WebImageWidget(Widget):
    """Image widget that works in both terminal and web modes.

    Automatically detects terminal capabilities and uses the best rendering method:
    - Terminal graphics (Kitty, Sixel, iTerm2) via textual-image
    - Web overlay for textual-serve/textual-web mode (base64 PNG via meta channel)

    In web mode, images bypass sixel encoding entirely. The PIL image is encoded
    as a base64 PNG and sent via the WebDriver's meta channel to the browser,
    where JavaScript creates an absolutely-positioned <img> overlay on the
    xterm.js canvas.

    Args:
        source: Image source (PIL Image, file path, numpy array, or matplotlib figure)
        max_width: Maximum width for display (pixels)
        max_height: Maximum height for display (pixels)
        alt_text: Alternative text for accessibility

    Example::

        from textual.app import App
        from textual_image_web import WebImageWidget

        class MyApp(App):
            def compose(self):
                yield WebImageWidget("path/to/image.png")

        MyApp().run()
    """

    DEFAULT_CSS = """
    WebImageWidget {
        width: auto;
        height: auto;
    }

    WebImageWidget > Static {
        width: 100%;
        height: 100%;
    }
    """

    def __init__(
        self,
        source: ImageSource,
        max_width: int = 800,
        max_height: int = 600,
        alt_text: str = "Image",
        **kwargs,
    ):
        super().__init__(**kwargs)
        self.source = source
        self.max_width = max_width
        self.max_height = max_height
        self.alt_text = alt_text
        self._pil_image: Optional[Image.Image] = None
        self._rendering_method: Optional[str] = None

    def on_mount(self) -> None:
        """Initialize the widget when mounted."""
        try:
            self._pil_image = to_pil_image(self.source)
            self._pil_image = resize_for_display(
                self._pil_image,
                self.max_width,
                self.max_height,
            )
            self._render_image()
        except Exception as e:
            self.mount(Static(f"[red]Error loading image: {e}[/red]"))

    def _render_image(self) -> None:
        """Render the image using the best available method."""
        if _is_web_driver():
            self._render_web_overlay()
        elif should_use_textual_image():
            caps = detect_terminal_capabilities()
            self._render_with_textual_image(caps.best_protocol)
        else:
            self._render_web_overlay()

    def _render_with_textual_image(self, protocol: Optional[str]) -> None:
        """Render using textual-image package."""
        try:
            from textual_image.widget import Image as TextualImage

            self._rendering_method = f"textual-image ({protocol})"

            self.mount(TextualImage(self._pil_image))

        except ImportError:
            self._render_web_overlay()
        except Exception as e:
            logger.warning(f"textual-image rendering failed: {e}, falling back to web")
            self._render_web_overlay()

    def _render_web_overlay(self) -> None:
        """Render by sending base64 PNG to browser via meta channel.

        In web mode, this sends a ``show_image`` meta message that the
        ImageServer's browser JS picks up to create an <img> overlay.
        No sixel encoding is performed.
        """
        self._rendering_method = "web (base64)"

        data_uri = pil_to_base64(self._pil_image)

        # Try to send via WebDriver meta channel
        if self._send_image_meta(data_uri):
            # Show a minimal placeholder in the terminal grid
            # (the actual image is displayed by browser JS overlay)
            self.mount(Static(
                f"[dim]{self.alt_text} "
                f"({self._pil_image.width}x{self._pil_image.height})[/dim]"
            ))
        else:
            # Not in web mode or no driver access - show info only
            markup = f"[dim]Image: {self.alt_text}[/dim]\n"
            markup += f"[dim]Size: {self._pil_image.width}x{self._pil_image.height}[/dim]\n"
            markup += f"[dim]Method: {self._rendering_method}[/dim]"
            self.mount(Static(markup))

    def _send_image_meta(self, data_uri: str) -> bool:
        """Send image data to the browser via the WebDriver meta channel.

        Returns True if the message was sent successfully.
        """
        try:
            driver = self.app._driver
            if driver is None or not hasattr(driver, "write_meta"):
                return False

            widget_id = self.id or f"img-{id(self)}"

            # Compute pixel position from widget's screen region
            # The browser JS positions the <img> at these coordinates
            x_px, y_px, w_px, h_px = self._compute_overlay_rect()

            driver.write_meta({
                "type": "show_image",
                "id": widget_id,
                "src": data_uri,
                "x": x_px,
                "y": y_px,
                "width": w_px,
                "height": h_px,
            })
            return True

        except Exception as e:
            logger.debug(f"Failed to send image meta: {e}")
            return False

    def _compute_overlay_rect(self) -> tuple[int, int, int, int]:
        """Compute the pixel rectangle for the image overlay.

        Returns (x, y, width, height) in CSS pixels, based on
        the widget's position in the terminal grid and the font size.
        """
        # Default cell size for web rendering (matches textual-serve default)
        # The browser's xterm.js uses the configured font size to determine
        # actual cell dimensions. We approximate with common monospace metrics.
        font_size = int(os.environ.get("TEXTUAL_FONT_SIZE", "16"))
        cell_w = font_size * 0.6   # typical monospace width/height ratio
        cell_h = font_size * 1.2   # typical line height

        try:
            region = self.region
            x_px = int(region.x * cell_w)
            y_px = int(region.y * cell_h)
            w_px = int(region.width * cell_w)
            h_px = int(region.height * cell_h)
        except Exception:
            # Fallback if region isn't available yet
            x_px = 0
            y_px = 0
            w_px = int(self._pil_image.width)
            h_px = int(self._pil_image.height)

        return x_px, y_px, w_px, h_px

    def on_resize(self, event) -> None:
        """Re-send overlay position when widget is resized."""
        if self._rendering_method == "web (base64)" and self._pil_image:
            data_uri = pil_to_base64(self._pil_image)
            self._send_image_meta(data_uri)

    def refresh_image(self, new_source: Optional[ImageSource] = None) -> None:
        """Refresh the displayed image.

        Args:
            new_source: Optional new image source. If None, reloads current source.
        """
        if new_source is not None:
            self.source = new_source

        # Hide current overlay
        self._send_hide_meta()
        self.remove_children()
        self.on_mount()

    def _send_hide_meta(self) -> None:
        """Send hide_image message to remove browser overlay."""
        try:
            driver = self.app._driver
            if driver and hasattr(driver, "write_meta"):
                widget_id = self.id or f"img-{id(self)}"
                driver.write_meta({
                    "type": "hide_image",
                    "id": widget_id,
                })
        except Exception:
            pass

    def on_hide(self) -> None:
        """The widget is out of sight (another tab, display: none): the browser overlay must go too."""
        if self._rendering_method == "web (base64)":
            self._send_hide_meta()

    def on_show(self) -> None:
        """Back in sight: put the overlay back."""
        if self._rendering_method == "web (base64)" and self._pil_image:
            self._send_image_meta(pil_to_base64(self._pil_image))

    def on_unmount(self) -> None:
        """Clean up overlay when widget is removed."""
        self._send_hide_meta()
