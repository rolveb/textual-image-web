# Visual Testing Guide

This guide explains how to visually test both terminal and web rendering modes.

## Test Image

We use `hnefi0.jpg` (1536×864, 55.5 KB) from [hnefi-s-corner](https://github.com/rolveb/hnefi-s-corner/blob/main/2025-01-26_favored_pasttime/hnefi0.jpg).

## Prerequisites

```bash
# Install package with web dependencies
pip install -e ".[web]"

# Optional: Install uvloop for ~1.9x performance boost
pip install uvloop
```

## Test 1: Terminal Rendering

Tests image display in terminal using textual-image protocols (Sixel, Kitty, iTerm2).

### Run Terminal Test

```bash
python test_terminal_rendering.py hnefi0.jpg
```

### What to Check

**Terminal Capability Detection:**
- Shows your terminal type
- Indicates if graphics protocols are supported
- Displays best available protocol (Sixel/Kitty/iTerm2/None)

**Image Display:**
- In supported terminals (iTerm2, Kitty, XTerm with sixel): Full-color image
- In other terminals: Fallback rendering
- Press `q` to quit

**Supported Terminals:**
- ✅ iTerm2 (macOS) - Inline images
- ✅ Kitty - Graphics protocol
- ✅ XTerm with sixel - Sixel protocol
- ✅ Windows Terminal - Fallback mode
- ✅ Alacritty - Fallback mode

## Test 2: Web Rendering

Tests image display via FastAPI/uvicorn web server with uvloop.

### Run Web Test

```bash
python test_web_rendering.py hnefi0.jpg
```

### Access the Web Interface

1. Server starts on: `http://127.0.0.1:8765`
2. Open the URL in your browser
3. You should see:
   - Image information (size, format)
   - The rendered image (1200×675 display size)
   - Zoom controls (In/Out/Reset)
   - Download button

### What to Check

**Server Status:**
- ✓ uvloop detected (if installed)
- Server running on port 8765
- No errors in terminal output

**Web Interface:**
- Image loads and displays correctly
- Original size: 1536×864
- Display size: 1200×675 (auto-resized)
- File size: 55.5 KB

**Interactive Controls:**
- Click "🔍 Zoom In" - Image should scale up
- Click "🔍 Zoom Out" - Image should scale down
- Click "↺ Reset" - Returns to 100%
- Click "💾 Download" - Downloads image
- Keyboard: `+` to zoom in, `-` to zoom out, `0` to reset

**Performance:**
- Initial page load: < 2 seconds
- Zoom/pan: Smooth, < 50ms response
- With uvloop: ~1.9x faster async operations

### Stop Server

Press `Ctrl+C` in the terminal.

## Test 3: Command-Line Interface

Test the main CLI:

```bash
# Terminal mode (auto-detect protocol)
python -m textual_image_web hnefi0.jpg

# Force specific protocol
python -m textual_image_web hnefi0.jpg --force-sixel
python -m textual_image_web hnefi0.jpg --force-kitty

# Web mode
python -m textual_image_web hnefi0.jpg --web --port 8000
```

## Test 4: Automated Tests

Run the full test suite:

```bash
# All tests (16 total)
pytest tests/ -v

# Just uvloop tests
pytest tests/test_uvloop.py -v

# Just basic functionality
pytest tests/test_basic.py -v
```

### Expected Results

```
tests/test_basic.py::test_import PASSED
tests/test_basic.py::test_detect_terminal_capabilities PASSED
tests/test_basic.py::test_to_pil_image_from_pil PASSED
tests/test_basic.py::test_to_pil_image_from_numpy_rgb PASSED
tests/test_basic.py::test_to_pil_image_from_numpy_grayscale PASSED
tests/test_basic.py::test_to_pil_image_invalid_source PASSED
tests/test_basic.py::test_pil_to_base64 PASSED
tests/test_basic.py::test_resize_for_display_no_resize_needed PASSED
tests/test_basic.py::test_resize_for_display_resize_needed PASSED
tests/test_basic.py::test_widget_creation PASSED
tests/test_uvloop.py::test_uvloop_installed PASSED
tests/test_uvloop.py::test_uvloop_event_loop_policy PASSED
tests/test_uvloop.py::test_uvloop_async_execution PASSED
tests/test_uvloop.py::test_uvicorn_with_uvloop PASSED
tests/test_uvloop.py::test_fastapi_with_uvloop PASSED
tests/test_uvloop.py::test_python_version_compatibility PASSED

======================== 16 passed =========================
```

## Troubleshooting

### Terminal Test Issues

**No image displays:**
- Check terminal capabilities with: `echo $TERM`
- Try forcing a protocol: `--force-sixel` or `--force-kitty`
- Some terminals don't support graphics protocols (expected)

**Image displays but looks wrong:**
- Terminal protocol mismatch
- Try a different protocol with `--force-*` flags

### Web Test Issues

**Port already in use:**
```bash
# Find and kill process using port 8765
lsof -ti:8765 | xargs kill -9

# Or use a different port
python test_web_rendering.py hnefi0.jpg --port 8888
```

**uvloop not detected:**
```bash
pip install uvloop
# Restart server
```

**Image doesn't load:**
- Check browser console for errors (F12)
- Verify server is running: `curl http://127.0.0.1:8765/health`
- Check terminal output for errors

## Performance Benchmarks

### Terminal Rendering
- Image load: < 100ms (varies by protocol)
- Sixel: ~50ms for 800×600
- Kitty: ~30ms for 800×600

### Web Rendering (with uvloop)
- Page load: < 2s
- Image display: < 100ms
- Zoom/pan: < 50ms
- async operations: 1.7-1.9x faster than standard asyncio

## Visual Quality Check

When testing, verify:
1. **Image clarity**: No distortion or artifacts
2. **Color accuracy**: Colors match original
3. **Scaling**: Proportions maintained
4. **Responsiveness**: UI responds smoothly
5. **Controls**: All buttons/shortcuts work

## Reporting Issues

If you find rendering issues:

1. Note your terminal type: `echo $TERM_PROGRAM $TERM`
2. Check capabilities: `python -c "from textual_image_web import detect_terminal_capabilities; print(detect_terminal_capabilities())"`
3. Try web mode as comparison
4. Report with screenshots/terminal output

---

**Questions?** Open an issue: https://github.com/rolveb/textual-image-web/issues
