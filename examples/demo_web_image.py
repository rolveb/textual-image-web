"""Demo app to test WebImageWidget in both terminal and web modes.

Run in terminal:
    python examples/demo_web_image.py

Run via ImageServer (web mode):
    python -m textual_image_web.serve 'python examples/demo_web_image.py'
    Then open http://localhost:8000 in browser.
"""
from PIL import Image
import numpy as np
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Header, Footer, Static

from textual_image_web import WebImageWidget


def make_gradient(width: int = 256, height: int = 256) -> Image.Image:
    """Create a colorful gradient test image."""
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    for y in range(height):
        for x in range(width):
            arr[y, x, 0] = int(255 * x / width)       # Red gradient
            arr[y, x, 1] = int(255 * y / height)       # Green gradient
            arr[y, x, 2] = int(255 * (1 - x / width))  # Blue gradient
    return Image.fromarray(arr)


def make_checkerboard(size: int = 256, cell: int = 32) -> Image.Image:
    """Create a checkerboard pattern."""
    arr = np.zeros((size, size, 3), dtype=np.uint8)
    for y in range(size):
        for x in range(size):
            if ((x // cell) + (y // cell)) % 2:
                arr[y, x] = [200, 200, 220]
            else:
                arr[y, x] = [40, 40, 60]
    return Image.fromarray(arr)


class DemoApp(App):
    CSS = """
    #image-panel {
        width: 60%;
        height: 100%;
    }
    #info-panel {
        width: 40%;
        height: 100%;
        padding: 1;
    }
    """

    BINDINGS = [("q", "quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            with Vertical(id="image-panel"):
                yield WebImageWidget(
                    make_gradient(),
                    alt_text="Gradient",
                    id="gradient",
                )
            with Vertical(id="info-panel"):
                yield Static(
                    "[bold]textual-image-web demo[/bold]\n\n"
                    "This app renders PIL images in Textual.\n\n"
                    "In terminal mode: uses sixel via textual-image.\n"
                    "In web mode: sends base64 PNG overlay to browser.\n\n"
                    "Press [bold]q[/bold] to quit."
                )
        yield Footer()


if __name__ == "__main__":
    DemoApp().run()
