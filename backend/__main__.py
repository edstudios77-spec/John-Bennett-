"""Start the API server with settings from .env: `python -m backend`."""

import uvicorn

from backend.core.config import get_settings

if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(
        "backend.main:create_app",
        factory=True,  # the app (and its database connection) is built when the server starts, not on import
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.app_env.value == "development",
    )
