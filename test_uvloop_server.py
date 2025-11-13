#!/usr/bin/env python3
"""Test script to verify uvloop integration with the web server.

This script:
1. Checks if uvloop is installed
2. Starts the web server with uvloop enabled
3. Verifies the server is running
4. Makes test requests to ensure functionality
"""

import asyncio
import sys
import time
from multiprocessing import Process

try:
    import uvloop
    print(f"✓ uvloop {uvloop.__version__} is installed")
except ImportError:
    print("✗ uvloop is not installed")
    print("Install with: pip install uvloop")
    sys.exit(1)

try:
    import uvicorn
    print(f"✓ uvicorn {uvicorn.__version__} is installed")
except ImportError:
    print("✗ uvicorn is not installed")
    sys.exit(1)


def start_server():
    """Start the FastAPI server with uvloop."""
    from textual_image_web.web_server import create_image_viewer_app

    app = create_image_viewer_app()

    # Run uvicorn with uvloop
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=8765,
        loop="uvloop",  # Use uvloop as the event loop
        log_level="info"
    )
    server = uvicorn.Server(config)
    server.run()


def test_server():
    """Test the server with requests."""
    import httpx

    # Wait for server to start
    time.sleep(2)

    base_url = "http://127.0.0.1:8765"

    try:
        # Test health endpoint
        response = httpx.get(f"{base_url}/health", timeout=5)
        if response.status_code == 200:
            print(f"✓ Health check passed: {response.json()}")
        else:
            print(f"✗ Health check failed: {response.status_code}")
            return False

        # Test root endpoint
        response = httpx.get(f"{base_url}/", timeout=5)
        if response.status_code == 200:
            print(f"✓ Root endpoint accessible (HTML page)")
        else:
            print(f"✗ Root endpoint failed: {response.status_code}")
            return False

        print("\n✓ All tests passed! The web server is working with uvloop.")
        return True

    except Exception as e:
        print(f"✗ Error testing server: {e}")
        return False


if __name__ == "__main__":
    print("\n=== Testing Web Server with uvloop ===\n")

    # Verify uvloop can be used
    print("1. Verifying uvloop installation...")
    uvloop.install()
    loop = asyncio.get_event_loop_policy()
    print(f"   Event loop policy: {type(loop).__name__}")

    print("\n2. Starting web server with uvloop...")
    # Start server in background process
    server_process = Process(target=start_server)
    server_process.start()

    print("\n3. Testing server endpoints...")
    try:
        success = test_server()
    finally:
        # Clean up
        print("\n4. Stopping server...")
        server_process.terminate()
        server_process.join(timeout=5)
        if server_process.is_alive():
            server_process.kill()
            server_process.join()

    sys.exit(0 if success else 1)
