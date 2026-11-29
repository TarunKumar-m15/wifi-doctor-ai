from __future__ import annotations

import uvicorn

from app.core.config import get_settings


def main() -> None:
    """Start the local diagnostic agent strictly on the loopback interface."""
    settings = get_settings()
    uvicorn.run(
        "app.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
