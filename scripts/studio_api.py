"""Supervised entry point for the existing loopback API."""
import asyncio
import os
import sys

import uvicorn

from backend.api.main import create_app


async def serve(port: int):
    # Load optional native video support before blocking on a Windows pipe.
    try:
        import cv2  # noqa: F401
    except ImportError:
        pass
    app = create_app(sys.stdin.readline().strip())
    server = uvicorn.Server(uvicorn.Config(
        app, host="127.0.0.1", port=port, proxy_headers=False, access_log=False,
        limit_concurrency=24, timeout_keep_alive=5, server_header=False, log_level="error"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        if task.done():
            await task
            return
        await asyncio.sleep(.05)
    print("READY", flush=True)
    # EOF includes unexpected launcher exit. Uvicorn runs the original lifespan cleanup.
    await asyncio.to_thread(os.read, 0, 1)
    server.should_exit = True
    await task


if __name__ == "__main__":
    asyncio.run(serve(int(sys.argv[1])))
