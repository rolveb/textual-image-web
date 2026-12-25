"""Web-based image rendering for Textual applications.

This package provides image rendering support for Textual TUI applications
with automatic fallback between terminal graphics protocols and web-based
rendering when running in textual-web mode.
"""

__version__ = "0.3.0"
__author__ = "Rolv Erlend Bredesen"
__license__ = "MIT"

from textual_image_web.widget import WebImageWidget
from textual_image_web.fast_widget import FastImageWidget
from textual_image_web.figure_widget import FigureWidget, FigureTabs, FigureToolbar
from textual_image_web.sixel_capture import (
    SixelCapture,
    validate_sixel,
    decode_sixel,
    compare_images,
    capture_app_output,
)
from textual_image_web.detection import detect_terminal_capabilities, TerminalCapabilities

__all__ = [
    "WebImageWidget",
    "FastImageWidget",
    "FigureWidget",
    "FigureTabs",
    "FigureToolbar",
    "ImageServer",
    "AppsServer",
    "SixelCapture",
    "validate_sixel",
    "decode_sixel",
    "compare_images",
    "capture_app_output",
    "detect_terminal_capabilities",
    "TerminalCapabilities",
    "__version__",
]


def __getattr__(name: str):
    # ImageServer needs textual-serve (the "serve" extra): load it only when somebody asks for it
    if name in ("ImageServer", "AppsServer"):
        from textual_image_web import serve
        return getattr(serve, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
