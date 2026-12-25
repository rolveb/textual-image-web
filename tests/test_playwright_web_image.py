"""Playwright end-to-end tests for web image overlay rendering.

Verifies that images actually appear in the browser when served via ImageServer.

Requires:
    pip install playwright
    playwright install chromium

Run:
    pytest tests/test_playwright_web_image.py -v

@version 0.2.0
@verified 2026-03-31
@author Rolv Erlend Bredesen
"""
from __future__ import annotations

import multiprocessing
import os
import signal
import socket
import sys
import time
from pathlib import Path

import pytest

# The test app lives alongside this file
# PLAYWRIGHT_CHANNEL=chrome uses the installed Chrome instead of playwright's own Chromium
_CHANNEL = os.environ.get("PLAYWRIGHT_CHANNEL") or None
_TEST_APP = Path(__file__).parent / "_test_web_app.py"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("", 0))
        return s.getsockname()[1]


def _run_server(port: int, app_path: str, several: bool | None = False) -> None:
    """Run the server in a subprocess."""
    from textual_image_web.serve import AppsServer, ImageServer
    image = f"{sys.executable} {app_path}"
    if several:
        server = AppsServer({"image": image}, {"shell": "PS1='prompt> ' exec sh"}, port=port)
    elif several is None:
        server = AppsServer({}, {"keys": "stty raw -echo; echo ready-for-keys; exec cat -v"}, port=port)
    else:
        server = ImageServer(image, host="localhost", port=port, title="Test Image App")
    server._secret = "test"
    server.serve()


def _wait_for_server(port: int, timeout: float = 15.0) -> bool:
    """Wait until the server is accepting connections."""
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        try:
            with socket.create_connection(("localhost", port), timeout=1.0):
                return True
        except (ConnectionRefusedError, OSError):
            time.sleep(0.3)
    return False


def _serve(several: bool | None):
    port = _find_free_port()
    proc = multiprocessing.Process(target=_run_server, args=(port, str(_TEST_APP), several), daemon=True)
    proc.start()
    if not _wait_for_server(port):
        proc.terminate()
        pytest.fail(f"Server did not start on port {port}")
    yield port
    proc.terminate()
    proc.join(timeout=5)
    if proc.is_alive():
        proc.kill()


@pytest.fixture(scope="module")
def server_port():
    """One app."""
    yield from _serve(False)


@pytest.fixture(scope="module")
def apps_port():
    """An app with an image and a terminal program on one page."""
    yield from _serve(True)


@pytest.fixture(scope="module")
def terminal_port():
    """One terminal program."""
    yield from _serve(None)


@pytest.mark.playwright
class TestWebImageOverlay:
    """End-to-end browser tests for image overlay rendering."""

    def test_page_loads(self, server_port):
        """Server serves the HTML page."""
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=_CHANNEL)
            page = browser.new_page()
            page.goto(f"http://localhost:{server_port}/login#test", wait_until="networkidle")

            page.wait_for_selector("#terminal", state="attached")
            terminal = page.locator("#terminal")
            assert terminal.count() == 1

            browser.close()

    def test_terminal_renders(self, server_port):
        """xterm.js terminal renders after connection."""
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=_CHANNEL)
            page = browser.new_page()
            page.goto(f"http://localhost:{server_port}/login#test")

            # Wait for the first-byte class (terminal connected)
            page.wait_for_selector("body.-first-byte", timeout=10_000)

            # xterm screen should be visible
            screen = page.locator(".xterm-screen")
            assert screen.count() >= 1

            browser.close()

    def test_image_overlay_appears(self, server_port):
        """Image overlay <img> elements appear in the DOM."""
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=_CHANNEL)
            page = browser.new_page()
            page.goto(f"http://localhost:{server_port}/login#test")

            # Wait for terminal to connect
            page.wait_for_selector("body.-first-byte", timeout=10_000)

            # Wait for image overlay to appear (the test app sends one)
            try:
                page.wait_for_selector(
                    "img.textual-image-overlay",
                    timeout=15_000,
                )
                overlay = page.locator("img.textual-image-overlay").first
                src = overlay.get_attribute("src")
                assert src is not None
                assert src.startswith("data:image/png;base64,")
                # Verify it has dimensions
                width = overlay.evaluate("el => el.style.width")
                height = overlay.evaluate("el => el.style.height")
                assert width, "Overlay should have width"
                assert height, "Overlay should have height"
            except Exception:
                # Take screenshot for debugging
                page.screenshot(path="/tmp/playwright_debug.png")
                raise

            browser.close()

    def test_image_overlay_has_valid_png(self, server_port):
        """The base64 data URI in the overlay is a valid PNG."""
        import base64
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=_CHANNEL)
            page = browser.new_page()
            page.goto(f"http://localhost:{server_port}/login#test")
            page.wait_for_selector("body.-first-byte", timeout=10_000)

            try:
                page.wait_for_selector(
                    "img.textual-image-overlay",
                    timeout=15_000,
                )
                overlay = page.locator("img.textual-image-overlay").first
                src = overlay.get_attribute("src")

                # Extract and validate the PNG
                b64_part = src.split(",", 1)[1]
                png_bytes = base64.b64decode(b64_part)
                assert png_bytes[:4] == b"\x89PNG", "Not a valid PNG"
                assert len(png_bytes) > 100, "PNG too small to be real"
            except Exception:
                page.screenshot(path="/tmp/playwright_debug_png.png")
                raise

            browser.close()

    def test_several_apps(self, apps_port):
        """F3 / F4 change the window, programs keep running, and a dropped file is not typed into a shell."""
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=_CHANNEL)
            page = browser.new_page()
            page.goto(f"http://localhost:{apps_port}/login#test")
            page.wait_for_selector("iframe.on")
            assert "#test" not in page.url and page.locator("iframe").count() == 1      # the other one has not started
            shell = page.frame(url="**/app/shell")
            shell.wait_for_selector("body.-first-byte", timeout=10_000)
            sent = "() => { window.sent = []; const s = window._tiwWebSocket, f = s.send.bind(s); s.send = d => { window.sent.push(d); f(d); }; }"
            shell.evaluate(sent)
            page.keyboard.type("echo $((6*7))x\n")
            page.wait_for_timeout(500)
            assert any('"stdin"' in m for m in shell.evaluate("window.sent"))
            shell.evaluate("""() => { window.sent.length = 0; const d = new DataTransfer(); d.items.add(new File(["rm x"], "a.txt"));
                document.getElementById("terminal").dispatchEvent(new DragEvent("drop", {dataTransfer: d, bubbles: true, cancelable: true})); }""")
            page.wait_for_timeout(700)
            assert not any('"stdin"' in m for m in shell.evaluate("window.sent"))
            page.keyboard.press("F4")
            image = page.wait_for_selector("iframe.on[title=image]").content_frame()
            image.wait_for_selector("img.textual-image-overlay", timeout=15_000)
            page.keyboard.press("F3")
            page.wait_for_selector("iframe.on[title=shell]")
            assert page.locator("iframe").count() == 2 and shell.evaluate("window._tiwWebSocket.readyState") == 1
            browser.close()

    def test_single_terminal_gets_all_keys(self, terminal_port):
        """No bar, keyboard at once, and F3 / F4 reach the program (byobu)."""
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, channel=_CHANNEL)
            page = browser.new_page()
            received = []
            page.on("websocket", lambda ws: ws.on("framereceived", lambda f: received.append(f if isinstance(f, bytes) else b"")))
            page.goto(f"http://localhost:{terminal_port}/login#test")
            page.wait_for_selector("body.-first-byte", timeout=10_000)
            page.wait_for_function("document.activeElement.className.includes('xterm-helper-textarea')")
            page.wait_for_timeout(300)
            page.keyboard.press("F3")
            page.keyboard.press("F4")
            f11 = "k => document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {key: 'F11', keyCode: 122, bubbles: true, cancelable: true, shiftKey: k}))"
            assert page.evaluate(f11, False) is True       # not cancelled: the browser goes full screen
            assert page.evaluate(f11, True) is False       # Shift+F11 belongs to byobu
            page.wait_for_timeout(700)
            assert page.locator("iframe, nav").count() == 0
            assert b"^[OR^[OS^[[23;2~" in b"".join(received)
            browser.close()
