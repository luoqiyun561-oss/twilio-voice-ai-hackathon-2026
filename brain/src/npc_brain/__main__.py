from __future__ import annotations

import uvicorn

from .app import create_app
from .config import Settings, server_address


def main() -> None:
    settings = Settings.from_env()
    host, port = server_address()
    uvicorn.run(create_app(settings), host=host, port=port)


if __name__ == "__main__":
    main()
