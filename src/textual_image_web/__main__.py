#!/usr/bin/env python
"""Command-line entry point for textual-image-web.

Usage:
    python -m textual_image_web image.png
    python -m textual_image_web image.png --force-sixel
    FORCE_SIXEL=1 python -m textual_image_web image.png
"""

import sys
from pathlib import Path
from argparse import ArgumentParser

from textual.app import App, ComposeResult
from textual.containers import Container
from textual.widgets import Header, Footer, Static

from textual_image_web import WebImageWidget, detect_terminal_capabilities


class ImageViewerApp(App):
    """Simple image viewer application."""
    
    CSS = """
    Container {
        align: center middle;
        height: 100%;
    }
    
    #info {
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
        
        with Container():
            yield WebImageWidget(self.image_path)
        
        # Show terminal capabilities
        caps = detect_terminal_capabilities()
        info_text = (
            f"📁 {self.image_path.name} | "
            f"🖥️  Terminal: {caps.terminal_type} | "
            f"🎨 Graphics: {caps.best_protocol or 'None (fallback to web)'}"
        )
        yield Static(info_text, id="info")
        
        yield Footer()


def main():
    """Main entry point."""
    parser = ArgumentParser(
        description="View images in the terminal using textual-image-web",
        epilog="Tip: Set FORCE_SIXEL=1 to force Sixel rendering if auto-detection fails"
    )
    parser.add_argument("image", type=Path, help="Path to image file")
    parser.add_argument(
        "--force-sixel",
        action="store_true",
        help="Force Sixel rendering (equivalent to FORCE_SIXEL=1)"
    )
    parser.add_argument(
        "--force-kitty",
        action="store_true",
        help="Force Kitty graphics protocol"
    )
    parser.add_argument(
        "--force-iterm2",
        action="store_true",
        help="Force iTerm2 inline images"
    )
    parser.add_argument(
        "--web",
        action="store_true",
        help="Start web server using textual-web"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Web server port (default: 8000)"
    )
    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Web server host (default: 127.0.0.1, use 0.0.0.0 for all interfaces)"
    )
    
    args = parser.parse_args()
    
    # Validate image path
    if not args.image.exists():
        print(f"❌ Error: Image file not found: {args.image}", file=sys.stderr)
        sys.exit(1)
    
    if not args.image.is_file():
        print(f"❌ Error: Not a file: {args.image}", file=sys.stderr)
        sys.exit(1)
    
    # Set environment variables if force flags are used
    import os
    if args.force_sixel:
        os.environ["FORCE_SIXEL"] = "1"
    if args.force_kitty:
        os.environ["FORCE_KITTY"] = "1"
    if args.force_iterm2:
        os.environ["FORCE_ITERM2"] = "1"
    if args.web:
        os.environ["TEXTUAL_WEB_MODE"] = "1"
    
    # Create and run app
    app = ImageViewerApp(args.image)
    
    if args.web:
        try:
            from textual_web.server import Server
            print(f"🌐 Starting web server on {args.host}:{args.port}...")
            if args.host == "0.0.0.0":
                print(f"   Access from this machine: http://localhost:{args.port}")
                print(f"   Access from network: http://<your-ip>:{args.port}")
            else:
                print(f"   Open http://{args.host}:{args.port} in your browser")
            print(f"   Press Ctrl+C to stop")
            server = Server(app, host=args.host, port=args.port)
            server.serve()
        except ImportError:
            print(
                "❌ Error: textual-web not installed.\n\n"
                "Try one of these installation methods:\n"
                "  1. uv pip install textual-web\n"
                "  2. If uvloop fails: uv pip install textual-web --no-deps && uv pip install starlette uvicorn websockets\n"
                "  3. Fallback: pip install textual-web",
                file=sys.stderr
            )
            sys.exit(1)
    else:
        app.run()


if __name__ == "__main__":
    main()
