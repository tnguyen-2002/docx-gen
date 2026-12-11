"""Windows / Desktop launcher entrypoint."""

from __future__ import annotations

from app import start_local_desktop_server

if __name__ == "__main__":
    start_local_desktop_server(8000)
