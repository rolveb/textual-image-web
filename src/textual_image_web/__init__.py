"""Web-based image rendering for Textual applications.

This package provides image rendering support for Textual TUI applications
with automatic fallback between terminal graphics protocols and web-based
rendering when running in textual-web mode.
"""

__version__ = "0.1.0"
__author__ = "Rolv Erlend Bredesen"
__license__ = "MIT"

from textual_image_web.widget import WebImageWidget
from textual_image_web.detection import detect_terminal_capabilities, TerminalCapabilities

__all__ = [
    "WebImageWidget",
    "detect_terminal_capabilities",
    "TerminalCapabilities",
    "__version__",
]
