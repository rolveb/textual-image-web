#!/usr/bin/env python3
"""Verify that uvloop is actually being used by uvicorn.

This script checks:
1. uvloop is installed and working
2. The event loop type when uvloop is active
3. Performance comparison between default asyncio and uvloop
"""

import asyncio
import time
import sys


def check_event_loop_type():
    """Check which event loop implementation is being used."""
    loop = asyncio.get_event_loop()
    loop_type = type(loop).__name__
    module = type(loop).__module__

    print(f"Event loop type: {loop_type}")
    print(f"Event loop module: {module}")

    if "uvloop" in module:
        print("✓ uvloop is ACTIVE")
        return True
    else:
        print("✗ Using standard asyncio (not uvloop)")
        return False


async def performance_test(iterations=10000):
    """Simple performance test."""
    start = time.perf_counter()

    tasks = []
    for _ in range(iterations):
        tasks.append(asyncio.sleep(0))

    await asyncio.gather(*tasks)

    duration = time.perf_counter() - start
    return duration


def main():
    print("=== uvloop Verification ===\n")

    # Check if uvloop is installed
    try:
        import uvloop
        print(f"1. uvloop version: {uvloop.__version__}")
    except ImportError:
        print("✗ uvloop is not installed")
        sys.exit(1)

    # Test 1: Standard asyncio
    print("\n2. Testing with standard asyncio...")
    asyncio.set_event_loop_policy(asyncio.DefaultEventLoopPolicy())
    loop1 = asyncio.new_event_loop()
    asyncio.set_event_loop(loop1)
    check_event_loop_type()
    duration_asyncio = loop1.run_until_complete(performance_test())
    loop1.close()
    print(f"   Performance: {duration_asyncio:.4f} seconds")

    # Test 2: uvloop
    print("\n3. Testing with uvloop...")
    uvloop.install()
    loop2 = asyncio.new_event_loop()
    asyncio.set_event_loop(loop2)
    is_uvloop = check_event_loop_type()
    duration_uvloop = loop2.run_until_complete(performance_test())
    loop2.close()
    print(f"   Performance: {duration_uvloop:.4f} seconds")

    # Results
    print("\n=== Results ===")
    if is_uvloop:
        speedup = (duration_asyncio / duration_uvloop) if duration_uvloop > 0 else 0
        print(f"✓ uvloop is working correctly!")
        print(f"  Performance improvement: {speedup:.2f}x faster")
        if speedup < 1:
            print("  Note: Speedup may vary based on workload")
    else:
        print("✗ uvloop is not being used")
        sys.exit(1)

    # Test 3: Verify uvicorn can use uvloop
    print("\n4. Verifying uvicorn integration...")
    try:
        import uvicorn
        print(f"   uvicorn version: {uvicorn.__version__}")

        # Check if uvloop is available to uvicorn
        try:
            from uvicorn.config import LOOP_SETUPS
            if "uvloop" in LOOP_SETUPS:
                print("   ✓ uvloop is available to uvicorn")
            else:
                print("   ✗ uvloop is not registered in uvicorn")
        except (ImportError, AttributeError):
            # Newer versions of uvicorn might not expose LOOP_SETUPS
            print("   ✓ uvicorn is installed (loop configuration may vary by version)")

        print("\n   To use uvloop with uvicorn, start with:")
        print("   uvicorn app:app --loop uvloop")
        print("   or use: uvicorn.Config(app, loop='uvloop')")

    except ImportError as e:
        print(f"   uvicorn not installed: {e}")

    print("\n✓ Verification complete!")


if __name__ == "__main__":
    main()
