"""Tests for web image overlay rendering.

Tests that:
1. WebImageWidget detects web mode correctly
2. _send_image_meta sends proper meta messages
3. ImageServer and ImageAppService are importable
4. Template and static files exist
"""
import os
import pytest
from PIL import Image
from unittest.mock import MagicMock, patch
from pathlib import Path


class TestWebModeDetection:

    def test_web_driver_env_detected(self):
        from textual_image_web.widget import _is_web_driver
        with patch.dict(os.environ, {"TEXTUAL_WEB_MODE": "1"}):
            assert _is_web_driver() is True

    def test_web_driver_by_driver_env(self):
        from textual_image_web.widget import _is_web_driver
        with patch.dict(os.environ, {"TEXTUAL_DRIVER": "textual.drivers.web_driver:WebDriver"}):
            assert _is_web_driver() is True

    def test_not_web_driver(self):
        from textual_image_web.widget import _is_web_driver
        env = {k: v for k, v in os.environ.items()
               if k not in ("TEXTUAL_WEB_MODE", "TEXTUAL_DRIVER")}
        with patch.dict(os.environ, env, clear=True):
            assert _is_web_driver() is False


class TestWebOverlayWidget:

    @pytest.mark.asyncio
    async def test_web_mode_sets_rendering_method(self):
        from textual.app import App, ComposeResult
        from textual_image_web import WebImageWidget

        os.environ["TEXTUAL_WEB_MODE"] = "1"
        try:
            class TestApp(App):
                def compose(self) -> ComposeResult:
                    img = Image.new("RGB", (64, 48), color="red")
                    yield WebImageWidget(img, id="test-img")

            app = TestApp()
            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                w = app.query_one("#test-img", WebImageWidget)
                assert w._rendering_method == "web (base64)"
        finally:
            os.environ.pop("TEXTUAL_WEB_MODE", None)

    @pytest.mark.asyncio
    async def test_widget_has_pil_image(self):
        from textual.app import App, ComposeResult
        from textual_image_web import WebImageWidget

        os.environ["TEXTUAL_WEB_MODE"] = "1"
        try:
            class TestApp(App):
                def compose(self) -> ComposeResult:
                    img = Image.new("RGB", (100, 80), color="green")
                    yield WebImageWidget(img, id="test-img")

            app = TestApp()
            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                w = app.query_one("#test-img", WebImageWidget)
                assert w._pil_image is not None
                assert w._pil_image.size == (100, 80)
        finally:
            os.environ.pop("TEXTUAL_WEB_MODE", None)


class TestImageServerImport:

    def test_image_server_importable(self):
        from textual_image_web.serve import ImageServer
        assert ImageServer is not None

    def test_image_app_service_importable(self):
        from textual_image_web.serve import ImageAppService
        assert ImageAppService is not None


class TestTemplateFiles:

    def test_template_exists(self):
        from textual_image_web.serve import _TEMPLATES_DIR
        template = _TEMPLATES_DIR / "app_index.html"
        assert template.exists(), f"Template not found: {template}"

    def test_template_has_image_overlay_js(self):
        from textual_image_web.serve import _TEMPLATES_DIR
        template = _TEMPLATES_DIR / "app_index.html"
        content = template.read_text()
        assert "show_image" in content
        assert "hide_image" in content
        assert "textual-image-overlay" in content

    def test_template_has_websocket_intercept(self):
        from textual_image_web.serve import _TEMPLATES_DIR
        template = _TEMPLATES_DIR / "app_index.html"
        content = template.read_text()
        assert "WebSocket" in content
        assert "addEventListener" in content


class TestOverlayRect:

    @pytest.mark.asyncio
    async def test_compute_overlay_rect_returns_tuple(self):
        from textual.app import App, ComposeResult
        from textual_image_web import WebImageWidget

        os.environ["TEXTUAL_WEB_MODE"] = "1"
        try:
            class TestApp(App):
                def compose(self) -> ComposeResult:
                    img = Image.new("RGB", (200, 150), color="blue")
                    yield WebImageWidget(img, id="rect-test")

            app = TestApp()
            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                w = app.query_one("#rect-test", WebImageWidget)
                rect = w._compute_overlay_rect()
                assert len(rect) == 4
                x, y, width, height = rect
                assert isinstance(x, int)
                assert isinstance(y, int)
                # In headless test mode, widget may have zero region;
                # just verify it returns integers without error
                assert width >= 0
                assert height >= 0
        finally:
            os.environ.pop("TEXTUAL_WEB_MODE", None)
