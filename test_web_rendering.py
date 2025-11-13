#!/usr/bin/env python3
"""Test web rendering with FastAPI server.

Usage:
    python test_web_rendering.py hnefi0.jpg

Then open http://localhost:8765 in your browser.
"""

import sys
from pathlib import Path
import uvicorn
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from PIL import Image

from textual_image_web.conversion import pil_to_base64, resize_for_display


def create_test_app(image_path: Path) -> FastAPI:
    """Create FastAPI app with test image."""
    app = FastAPI(title="Web Rendering Test")

    # Load and prepare image
    img = Image.open(image_path)
    original_size = img.size
    resized_img = resize_for_display(img, max_width=1200, max_height=800)
    resized_size = resized_img.size
    data_uri = pil_to_base64(resized_img)

    @app.get("/", response_class=HTMLResponse)
    async def root():
        return f"""
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Web Rendering Test - {image_path.name}</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{
            font-family: system-ui, -apple-system, sans-serif;
            background: #0f172a;
            color: #e2e8f0;
            padding: 20px;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
        }}
        .header {{
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            padding: 24px;
            margin-bottom: 20px;
        }}
        h1 {{
            margin: 0 0 8px 0;
            color: #60a5fa;
            font-size: 28px;
        }}
        .info {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 12px;
            margin-top: 16px;
        }}
        .info-item {{
            background: #0f172a;
            padding: 12px;
            border-radius: 8px;
            border: 1px solid #334155;
        }}
        .info-label {{
            color: #94a3b8;
            font-size: 13px;
            margin-bottom: 4px;
        }}
        .info-value {{
            color: #e2e8f0;
            font-size: 16px;
            font-weight: 600;
        }}
        .image-container {{
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            padding: 24px;
            text-align: center;
        }}
        .image-wrapper {{
            position: relative;
            display: inline-block;
            max-width: 100%;
        }}
        img {{
            max-width: 100%;
            height: auto;
            border-radius: 8px;
            border: 2px solid #334155;
            transition: transform 0.3s ease;
        }}
        .controls {{
            margin-top: 20px;
            display: flex;
            gap: 12px;
            justify-content: center;
            flex-wrap: wrap;
        }}
        button {{
            background: #334155;
            border: 1px solid #475569;
            color: #e2e8f0;
            padding: 10px 20px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 14px;
            font-weight: 500;
            transition: all 0.2s;
        }}
        button:hover {{
            background: #475569;
            border-color: #60a5fa;
        }}
        button:active {{
            transform: scale(0.98);
        }}
        .success {{
            color: #22c55e;
            font-weight: 600;
        }}
        .zoom-level {{
            margin-top: 12px;
            color: #94a3b8;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🌐 Web Rendering Test</h1>
            <p><span class="success">✓ uvloop enabled</span> | FastAPI + Uvicorn</p>

            <div class="info">
                <div class="info-item">
                    <div class="info-label">Image File</div>
                    <div class="info-value">{image_path.name}</div>
                </div>
                <div class="info-item">
                    <div class="info-label">Original Size</div>
                    <div class="info-value">{original_size[0]} × {original_size[1]}</div>
                </div>
                <div class="info-item">
                    <div class="info-label">Display Size</div>
                    <div class="info-value">{resized_size[0]} × {resized_size[1]}</div>
                </div>
                <div class="info-item">
                    <div class="info-label">File Size</div>
                    <div class="info-value">{image_path.stat().st_size / 1024:.1f} KB</div>
                </div>
            </div>
        </div>

        <div class="image-container">
            <div class="image-wrapper">
                <img id="testImage" src="{data_uri}" alt="Test image">
            </div>

            <div class="controls">
                <button onclick="zoomImage(1.2)">🔍 Zoom In</button>
                <button onclick="zoomImage(0.8)">🔍 Zoom Out</button>
                <button onclick="resetZoom()">↺ Reset</button>
                <button onclick="downloadImage()">💾 Download</button>
            </div>

            <div class="zoom-level" id="zoomLevel">Zoom: 100%</div>
        </div>
    </div>

    <script>
        let currentZoom = 1.0;
        const img = document.getElementById('testImage');
        const zoomLevel = document.getElementById('zoomLevel');

        function zoomImage(factor) {{
            currentZoom = Math.max(0.2, Math.min(5, currentZoom * factor));
            updateZoom();
        }}

        function resetZoom() {{
            currentZoom = 1.0;
            updateZoom();
        }}

        function updateZoom() {{
            img.style.transform = `scale(${{currentZoom}})`;
            zoomLevel.textContent = `Zoom: ${{Math.round(currentZoom * 100)}}%`;
        }}

        function downloadImage() {{
            const link = document.createElement('a');
            link.href = img.src;
            link.download = '{image_path.name}';
            link.click();
        }}

        // Keyboard shortcuts
        document.addEventListener('keydown', (e) => {{
            if (e.key === '=') zoomImage(1.2);
            else if (e.key === '-') zoomImage(0.8);
            else if (e.key === '0') resetZoom();
        }});

        console.log('✓ Web rendering test loaded');
        console.log('Keyboard shortcuts: +/- to zoom, 0 to reset');
    </script>
</body>
</html>
        """

    @app.get("/health")
    async def health():
        return {
            "status": "healthy",
            "image": str(image_path),
            "original_size": f"{original_size[0]}x{original_size[1]}",
            "display_size": f"{resized_size[0]}x{resized_size[1]}"
        }

    return app


def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Usage: python test_web_rendering.py <image-path>")
        print("Example: python test_web_rendering.py hnefi0.jpg")
        sys.exit(1)

    image_path = Path(sys.argv[1])
    if not image_path.exists():
        print(f"Error: Image not found: {image_path}")
        sys.exit(1)

    print("=" * 60)
    print("Web Rendering Test")
    print("=" * 60)
    print(f"Image: {image_path}")
    print(f"Size: {image_path.stat().st_size / 1024:.1f} KB")
    print()

    # Check uvloop
    try:
        import uvloop
        print(f"✓ uvloop {uvloop.__version__} detected")
        print("  Performance: ~1.9x faster than standard asyncio")
    except ImportError:
        print("⚠ uvloop not installed (optional)")
        print("  Install with: pip install uvloop")
    print()

    app = create_test_app(image_path)

    host = "127.0.0.1"
    port = 8765

    print("Starting web server...")
    print(f"URL: http://{host}:{port}")
    print()
    print("Controls:")
    print("  Browser: Click zoom buttons or use +/- keys")
    print("  Terminal: Press Ctrl+C to stop")
    print("=" * 60)
    print()

    # Run with uvloop if available
    try:
        uvicorn.run(app, host=host, port=port, loop="uvloop", log_level="info")
    except Exception:
        # Fallback without uvloop
        uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
