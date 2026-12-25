"""Minimal Textual app for Playwright testing.

Displays a WebImageWidget with a solid-color test image.
Used by test_playwright_web_image.py via ImageServer.
"""
from PIL import Image
from textual.app import App, ComposeResult
from textual.widgets import Static

from textual_image_web import WebImageWidget


class TestWebApp(App):
    """Minimal app with one image widget for testing."""

    CSS = """
    #test-image {
        width: 40;
        height: 12;
    }
    """

    def compose(self) -> ComposeResult:
        # Create a simple solid-color image
        img = Image.new("RGB", (200, 150), color=(50, 120, 200))
        yield Static("Test Image App")
        yield WebImageWidget(img, alt_text="Test Image", id="test-image")


if __name__ == "__main__":
    TestWebApp().run()
