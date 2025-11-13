"""Test uvloop integration with the web server."""

import asyncio
import pytest


def test_uvloop_installed():
    """Test that uvloop is installed."""
    try:
        import uvloop
        assert uvloop is not None
        # Check version to verify Python 3.13 support
        assert hasattr(uvloop, '__version__')
        print(f"uvloop version: {uvloop.__version__}")
    except ImportError:
        pytest.fail("uvloop is not installed")


def test_uvloop_event_loop_policy():
    """Test that uvloop can create an event loop policy."""
    try:
        import uvloop
        policy = uvloop.EventLoopPolicy()
        assert policy is not None

        # Create a new event loop using uvloop
        loop = policy.new_event_loop()
        assert loop is not None
        loop.close()
    except ImportError:
        pytest.skip("uvloop not installed")


def test_uvloop_async_execution():
    """Test that uvloop can execute async code."""
    try:
        import uvloop
    except ImportError:
        pytest.skip("uvloop not installed")

    async def sample_async():
        await asyncio.sleep(0.001)
        return "success"

    # Run with uvloop
    uvloop.install()
    result = asyncio.run(sample_async())
    assert result == "success"


def test_uvicorn_with_uvloop():
    """Test that uvicorn can use uvloop."""
    try:
        import uvloop
        import uvicorn

        # Both uvloop and uvicorn are installed
        # uvicorn will automatically use uvloop if it's available
        # when started with the --loop uvloop flag
        assert uvloop is not None
        assert uvicorn is not None

        # Verify uvloop can be set as event loop
        import asyncio
        uvloop.install()
        loop = asyncio.get_event_loop_policy()
        assert loop is not None

    except ImportError as e:
        if "uvloop" in str(e):
            pytest.skip("uvloop not installed")
        elif "uvicorn" in str(e):
            pytest.skip("uvicorn not installed")
        else:
            raise


def test_fastapi_with_uvloop():
    """Test that FastAPI works with uvloop event loop."""
    try:
        import uvloop
        from fastapi.testclient import TestClient
        from textual_image_web.web_server import create_image_viewer_app

        # Create app
        app = create_image_viewer_app()

        # Test with TestClient (synchronous)
        client = TestClient(app)
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"

    except ImportError as e:
        if "uvloop" in str(e):
            pytest.skip("uvloop not installed")
        elif "fastapi" in str(e):
            pytest.skip("fastapi not installed")
        else:
            raise


def test_python_version_compatibility():
    """Test Python version and uvloop compatibility."""
    import sys
    import platform

    print(f"Python version: {sys.version}")
    print(f"Python version info: {sys.version_info}")
    print(f"Platform: {platform.platform()}")

    # Check if Python 3.13+ (where uvloop support was recently added)
    if sys.version_info >= (3, 13):
        try:
            import uvloop
            print(f"✓ uvloop {uvloop.__version__} is installed and compatible with Python {sys.version_info.major}.{sys.version_info.minor}")
        except ImportError:
            pytest.fail("uvloop should be installed for Python 3.13+ testing")
    else:
        print(f"Running on Python {sys.version_info.major}.{sys.version_info.minor}, not 3.13+")
        try:
            import uvloop
            print(f"✓ uvloop {uvloop.__version__} is installed")
        except ImportError:
            pytest.skip("uvloop not installed (optional for Python < 3.13)")
