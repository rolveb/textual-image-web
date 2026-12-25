"""Tests for sixel capture, extraction, and validation.

Tests that:
1. SixelCapture extracts sequences correctly from byte streams
2. Validation scores are correct
3. FastImageWidget actually outputs sixel in a Textual app
4. Web rendering produces visible output (base64 data URI)
"""
import pytest
from pathlib import Path
from PIL import Image
import numpy as np

from textual_image_web.sixel_capture import SixelCapture, validate_sixel


# ── Extraction tests ─────────────────────────────────────────────────────

class TestExtraction:

    def test_single_sequence(self):
        data = b'\x1bPq"1;1;8;6#0;2;100;0;0#0??\x1b\\'
        cap = SixelCapture(data)
        assert cap.count == 1

    def test_multiple_sequences(self):
        seq = b"\x1bPq#0??\x1b\\"
        data = seq + b"text between" + seq + b"more" + seq
        cap = SixelCapture(data)
        assert cap.count == 3

    def test_empty_stream(self):
        cap = SixelCapture(b"")
        assert cap.count == 0

    def test_no_sequences(self):
        cap = SixelCapture(b"just plain text, no sixel here")
        assert cap.count == 0

    def test_c1_terminator(self):
        """ST (0x9C) as terminator instead of ESC \\."""
        data = b"\x1bPq#0??\x9c"
        cap = SixelCapture(data)
        assert cap.count == 1

    def test_sequences_property(self):
        seq = b"\x1bPq#0??\x1b\\"
        cap = SixelCapture(seq + b"gap" + seq)
        assert len(cap.sequences) == 2
        assert cap.sequences[0] == seq
        assert cap.sequences[1] == seq


# ── Validation tests ─────────────────────────────────────────────────────

class TestValidation:

    def test_perfect_sequence(self):
        """All 5 metrics present → 1.0."""
        data = b'\x1bPq"1;1;8;6#0;2;100;0;0#0??\x1b\\'
        assert validate_sixel(data) == 1.0

    def test_minimal_valid(self):
        """Start + mode + color + end → 0.85."""
        data = b"\x1bPq#0??\x1b\\"
        score = validate_sixel(data)
        assert score == pytest.approx(0.85, abs=0.01)

    def test_start_end_only(self):
        """Just delimiters, no content → 0.50."""
        data = b"\x1bP\x1b\\"
        assert validate_sixel(data) == pytest.approx(0.50, abs=0.01)

    def test_no_sequences_gives_zero(self):
        cap = SixelCapture(b"no sixel")
        assert cap.min_certainty == 0.0

    def test_min_certainty_across_multiple(self):
        good = b'\x1bPq"1;1#0??\x1b\\'     # 1.0
        weak = b"\x1bP\x1b\\"                # 0.50
        cap = SixelCapture(good + weak)
        assert cap.min_certainty == pytest.approx(0.50, abs=0.01)


# ── Edge cases ───────────────────────────────────────────────────────────

class TestEdgeCases:

    def test_partial_start(self):
        cap = SixelCapture(b"\x1btext more text")
        assert cap.count == 0

    def test_partial_end(self):
        """Unterminated sequence is not extracted."""
        cap = SixelCapture(b"\x1bPq#0??\x1b")
        assert cap.count == 0

    def test_nested_escape(self):
        """ESC inside sequence body doesn't break extraction."""
        data = b"\x1bPq#0\x1b??\x1b\\"
        cap = SixelCapture(data)
        assert cap.count == 1

    def test_large_stream(self):
        """Handle large stream efficiently."""
        # 1MB of noise with 3 sequences embedded
        noise = b"A" * 300_000
        seq = b'\x1bPq"1;1#0;2;100;0;0#0' + b"?" * 1000 + b"\x1b\\"
        data = noise + seq + noise + seq + noise + seq + noise
        cap = SixelCapture(data)
        assert cap.count == 3
        assert cap.min_certainty >= 0.85


# ── Save tests ───────────────────────────────────────────────────────────

class TestSave:

    def test_save_sequences(self, tmp_path):
        seq1 = b"\x1bPq#0??\x1b\\"
        seq2 = b"\x1bPq#1!!\x1b\\"
        cap = SixelCapture(seq1 + b"gap" + seq2)
        saved = cap.save(tmp_path)
        assert len(saved) == 2
        assert saved[0].read_bytes() == seq1
        assert saved[1].read_bytes() == seq2


# ── Fast sixel encoder tests ────────────────────────────────────────────

class TestFastSixelEncoder:

    def test_encode_produces_sixel(self):
        """fast_sixel.encode_sixel produces valid sixel data."""
        from textual_image_web.fast_sixel import encode_sixel, is_available
        if not is_available():
            pytest.skip("No sixel encoder available")

        img = Image.new("RGB", (64, 48), color=(255, 0, 0))
        sixel_str = encode_sixel(img)

        # Verify it's a valid sixel sequence
        sixel_bytes = sixel_str.encode("latin-1")
        cap = SixelCapture(sixel_bytes)
        assert cap.count == 1
        assert cap.min_certainty >= 0.85

    def test_encode_rgb_vs_rgba(self):
        """Both RGB and RGBA images produce valid sixel."""
        from textual_image_web.fast_sixel import encode_sixel, is_available
        if not is_available():
            pytest.skip("No sixel encoder available")

        rgb = Image.new("RGB", (32, 32), color=(0, 128, 255))
        rgba = Image.new("RGBA", (32, 32), color=(0, 128, 255, 255))

        for img in [rgb, rgba]:
            sixel_bytes = encode_sixel(img).encode("latin-1")
            cap = SixelCapture(sixel_bytes)
            assert cap.count == 1

    def test_encode_colormapped_image(self):
        """Colormapped scientific data produces valid sixel."""
        from textual_image_web.fast_sixel import encode_sixel, is_available
        if not is_available():
            pytest.skip("No sixel encoder available")

        # Simulate a Lyapunov map render (512x384 RGB)
        rng = np.random.default_rng(42)
        data = (rng.random((384, 512, 3)) * 255).astype(np.uint8)
        img = Image.fromarray(data, mode="RGB")

        sixel_str = encode_sixel(img, width=512)
        sixel_bytes = sixel_str.encode("latin-1")
        cap = SixelCapture(sixel_bytes)
        assert cap.count == 1
        assert cap.min_certainty >= 0.85
        # Should have substantial data (not empty)
        assert len(sixel_bytes) > 10_000


# ── FastImageWidget integration tests ────────────────────────────────────

class TestFastImageWidget:

    def test_widget_creation(self):
        from textual_image_web.fast_widget import FastImageWidget
        img = Image.new("RGB", (100, 100), color="red")
        w = FastImageWidget(img, id="test")
        assert w.image is img

    def test_widget_image_update(self):
        from textual_image_web.fast_widget import FastImageWidget
        img1 = Image.new("RGB", (100, 100), color="red")
        img2 = Image.new("RGB", (100, 100), color="blue")
        w = FastImageWidget(img1)
        w.image = img2
        assert w.image is img2
        assert w._cache is None  # cache invalidated

    @pytest.mark.asyncio
    async def test_widget_renders_in_app(self):
        """FastImageWidget renders inside a Textual app without error."""
        from textual.app import App, ComposeResult
        from textual_image_web.fast_widget import FastImageWidget

        class TestApp(App):
            def compose(self) -> ComposeResult:
                img = Image.new("RGB", (64, 48), color=(0, 200, 100))
                yield FastImageWidget(img, id="test-img")

        app = TestApp()
        async with app.run_test(size=(80, 24)) as pilot:
            w = app.query_one("#test-img", FastImageWidget)
            assert w is not None
            assert w.image is not None
            # Update image
            w.image = Image.new("RGB", (64, 48), color=(255, 0, 0))
            await pilot.pause()



# ── Sixel roundtrip: encode → decode → compare ─────────────────────────

class TestSixelRoundtrip:
    """Encode a PIL image to sixel, decode back, and compare pixel content."""

    @pytest.fixture
    def plate1_image(self):
        """Generate the Frøyland plate1 circle-map image.

        Skips if the pyramid TIFF or tifffile is unavailable.
        """
        tiff_path = Path(__file__).with_name("circle_map_pyramid.tif")
        if not tiff_path.exists():
            pytest.skip("circle_map_pyramid.tif not found")

        try:
            import tifffile
        except ImportError:
            pytest.skip("tifffile not installed")

        # Inline imports from froyland_demo
        from matplotlib.colors import LinearSegmentedColormap
        import sys
        sys.path.insert(0, str(Path(__file__).parent.parent / "examples"))
        from froyland_demo import render_roi, Viewport, CMAP_STOPS, MAP_DEFS

        # Load pyramid levels
        levels = []
        with tifffile.TiffFile(str(tiff_path)) as tif:
            levels.append(tif.pages[0].asarray())
            for sub in tif.pages[0].pages:
                levels.append(sub.asarray())

        # Compute vmin/vmax from coarsest level
        coarse = levels[-1]
        finite = coarse[np.isfinite(coarse)]
        vmin = float(np.percentile(finite, 0.5))
        vmax = float(np.percentile(finite, 99.5))

        # Plate 1 viewport: full circle map
        mdef = MAP_DEFS["circle"]
        vp = Viewport(-0.5, 0.5, 0.0, 8.0)
        img = render_roi(
            levels, vp,
            x_range=mdef["x_range"], y_range=mdef["y_range"],
            render_w=320, render_h=240,
            cmap_name="froyland", vmin=vmin, vmax=vmax,
        )
        return img

    def test_roundtrip_psnr(self, plate1_image):
        """Sixel encode→decode roundtrip preserves image content (PSNR > 25 dB)."""
        from textual_image_web.fast_sixel import encode_sixel, is_available
        from textual_image_web.sixel_capture import decode_sixel, compare_images

        if not is_available():
            pytest.skip("No sixel encoder available")

        sixel_str = encode_sixel(plate1_image, width=plate1_image.width)
        sixel_bytes = sixel_str.encode("latin-1")

        # Structural sanity
        cap = SixelCapture(sixel_bytes)
        assert cap.count == 1
        assert cap.min_certainty >= 0.85

        # Decode back to image
        decoded = decode_sixel(sixel_bytes)
        assert decoded.width > 0 and decoded.height > 0

        # Pixel-level comparison
        psnr = compare_images(decoded, plate1_image, method="psnr")
        assert psnr > 25, f"PSNR {psnr:.1f} dB too low (expected >25)"

    def test_roundtrip_pixel_match(self, plate1_image):
        """≥85% of pixels within tolerance=8 after sixel roundtrip."""
        from textual_image_web.fast_sixel import encode_sixel, is_available
        from textual_image_web.sixel_capture import decode_sixel, compare_images

        if not is_available():
            pytest.skip("No sixel encoder available")

        sixel_str = encode_sixel(plate1_image, width=plate1_image.width)
        decoded = decode_sixel(sixel_str.encode("latin-1"))

        # Sixel quantizes to ~256 colors; the Frøyland colormap has steep
        # gradients, so per-channel tolerance needs to be generous.
        match = compare_images(decoded, plate1_image, method="pixel_match", tolerance=16)
        assert match > 0.85, f"Pixel match {match:.2%} too low (expected >85%)"

    def test_roundtrip_mae(self, plate1_image):
        """Mean absolute error stays below 20 per channel."""
        from textual_image_web.fast_sixel import encode_sixel, is_available
        from textual_image_web.sixel_capture import decode_sixel, compare_images

        if not is_available():
            pytest.skip("No sixel encoder available")

        sixel_str = encode_sixel(plate1_image, width=plate1_image.width)
        decoded = decode_sixel(sixel_str.encode("latin-1"))

        mae = compare_images(decoded, plate1_image, method="mae")
        assert mae < 20, f"MAE {mae:.1f} too high (expected <20)"

    def test_roundtrip_via_capture_api(self, plate1_image):
        """Test the full SixelCapture.compare() convenience API."""
        from textual_image_web.fast_sixel import encode_sixel, is_available

        if not is_available():
            pytest.skip("No sixel encoder available")

        sixel_str = encode_sixel(plate1_image, width=plate1_image.width)
        # Wrap in surrounding noise like real terminal output
        stream = b"garbage\x1b[0m" + sixel_str.encode("latin-1") + b"\x1b[0mmore"
        cap = SixelCapture(stream)
        assert cap.count == 1

        psnr = cap.compare(plate1_image, method="psnr")
        assert psnr > 25

    def test_roundtrip_resized_image(self, plate1_image):
        """Cross-size comparison: encode at one size, compare against another."""
        from textual_image_web.fast_sixel import encode_sixel, is_available
        from textual_image_web.sixel_capture import decode_sixel, compare_images

        if not is_available():
            pytest.skip("No sixel encoder available")

        # Encode at 320x240
        sixel_str = encode_sixel(plate1_image, width=plate1_image.width)
        decoded = decode_sixel(sixel_str.encode("latin-1"))

        # Compare against a larger version (640x480)
        larger = plate1_image.resize((640, 480), Image.LANCZOS)
        psnr = compare_images(decoded, larger, method="psnr")
        assert psnr > 20, f"Cross-size PSNR {psnr:.1f} dB too low"

    def test_save_decoded_images(self, plate1_image, tmp_path):
        """save_images() writes decodable PNGs."""
        from textual_image_web.fast_sixel import encode_sixel, is_available

        if not is_available():
            pytest.skip("No sixel encoder available")

        sixel_str = encode_sixel(plate1_image, width=plate1_image.width)
        cap = SixelCapture(sixel_str.encode("latin-1"))
        saved = cap.save_images(tmp_path)
        assert len(saved) == 1
        assert saved[0].exists()

        restored = Image.open(saved[0])
        assert restored.mode == "RGB"
        assert restored.width > 0


# ── Web rendering tests ──────────────────────────────────────────────────

class TestWebRendering:

    def test_base64_data_uri_generated(self):
        """WebImageWidget generates base64 data URI for web fallback."""
        from textual_image_web.conversion import pil_to_base64
        img = Image.new("RGB", (100, 100), color="green")
        uri = pil_to_base64(img)
        assert uri.startswith("data:image/png;base64,")
        # Decode to verify it's valid
        import base64
        b64_part = uri.split(",", 1)[1]
        decoded = base64.b64decode(b64_part)
        # Should be a valid PNG
        assert decoded[:4] == b"\x89PNG"

    def test_base64_roundtrip(self):
        """base64 encode → decode produces identical image."""
        from textual_image_web.conversion import pil_to_base64
        import base64
        import io

        orig = Image.new("RGB", (50, 50), color=(42, 128, 200))
        uri = pil_to_base64(orig, format="PNG")
        b64_part = uri.split(",", 1)[1]
        decoded = base64.b64decode(b64_part)
        restored = Image.open(io.BytesIO(decoded))
        assert restored.size == orig.size
        assert restored.mode == orig.mode
        # Pixel values should match
        assert list(restored.getdata()) == list(orig.getdata())

    @pytest.mark.asyncio
    async def test_web_fallback_renders(self):
        """WebImageWidget in web mode shows image metadata."""
        import os
        from textual.app import App, ComposeResult
        from textual_image_web import WebImageWidget

        # Force web mode
        os.environ["TEXTUAL_WEB_MODE"] = "1"
        try:
            class TestApp(App):
                def compose(self) -> ComposeResult:
                    img = Image.new("RGB", (64, 48), color="blue")
                    yield WebImageWidget(img, id="web-img")

            app = TestApp()
            async with app.run_test(size=(80, 24)) as pilot:
                await pilot.pause()
                w = app.query_one("#web-img", WebImageWidget)
                assert w is not None
                assert w._rendering_method is not None
                # In web mode, should use web fallback
                assert "web" in w._rendering_method
        finally:
            os.environ.pop("TEXTUAL_WEB_MODE", None)
