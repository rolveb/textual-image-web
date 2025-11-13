#!/usr/bin/env python3
"""Test terminal rendering with textual-image-web.

Usage:
    python test_terminal_rendering.py hnefi0.jpg
"""

import sys
from pathlib import Path
from textual.app import App, ComposeResult
from textual.widgets import Header, Footer, Static
from textual.containers import Container

# Import from the local package
from textual_image_web import WebImageWidget, detect_terminal_capabilities


class TerminalImageTest(App):
    """Test app for terminal image rendering."""

    CSS = """
    Container {
        align: center middle;
        height: 100%;
    }

    #info {
        dock: top;
        height: 5;
        background: $panel;
        padding: 1;
    }

    #footer-info {
        dock: bottom;
        height: 3;
        background: $panel;
        padding: 1;
    }
    """

    BINDINGS = [
        ("q", "quit", "Quit"),
    ]

    def __init__(self, image_path: Path):
        super().__init__()
        self.image_path = image_path

    def compose(self) -> ComposeResult:
        """Compose the UI."""
        yield Header()

        # Show terminal capabilities
        caps = detect_terminal_capabilities()
        info_text = (
            f"🖥️  Terminal: {caps.terminal_type}\n"
            f"🎨 Best Protocol: {caps.best_protocol or 'None (fallback mode)'}\n"
            f"📊 Graphics Support: {caps.supports_graphics}\n"
            f"📁 Image: {self.image_path.name} (1536x864)"
        )
        yield Static(info_text, id="info")

        # Display image
        with Container():
            yield WebImageWidget(
                self.image_path,
                max_width=1200,
                max_height=800,
                alt_text="Hnefi test image"
            )

        # Footer info
        footer_text = (
            f"Press 'q' to quit | "
            f"Testing terminal rendering in {caps.terminal_type}"
        )
        yield Static(footer_text, id="footer-info")

        yield Footer()


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: python test_terminal_rendering.py <image-path>")
        print("Example: python test_terminal_rendering.py hnefi0.jpg")
        sys.exit(1)

    image_path = Path(sys.argv[1])
    if not image_path.exists():
        print(f"Error: Image not found: {image_path}")
        sys.exit(1)

    print("=" * 60)
    print("Terminal Rendering Test")
    print("=" * 60)
    print(f"Image: {image_path}")
    print(f"Size: {image_path.stat().st_size / 1024:.1f} KB")
    print()

    # Detect capabilities
    caps = detect_terminal_capabilities()
    print(f"Terminal: {caps.terminal_type}")
    print(f"Graphics Support: {caps.supports_graphics}")
    print(f"Best Protocol: {caps.best_protocol or 'None'}")
    print()
    print("Starting Textual app...")
    print("=" * 60)
    print()

    app = TerminalImageTest(image_path)
    app.run()


if __name__ == "__main__":
    main()
