"""Single-user loopback entry point. No model worker is implicitly enabled."""
import os
import uvicorn

from .main import create_app


if __name__ == "__main__":
    app = create_app(os.environ.pop("SCENESEEK_API_TOKEN", ""))
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False, access_log=False,
                limit_concurrency=24, timeout_keep_alive=5, server_header=False)
