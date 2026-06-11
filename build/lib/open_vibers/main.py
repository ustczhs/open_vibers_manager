from __future__ import annotations

import argparse
import logging

import uvicorn

from open_vibers.api.app import create_app
from open_vibers.config import get_config
from open_vibers.pipeline import refresh_all
from open_vibers.scanner import scan_repositories


def main() -> None:
    parser = argparse.ArgumentParser(description="Open Vibers Manager")
    sub = parser.add_subparsers(dest="command")

    serve_parser = sub.add_parser("serve", help="Start web dashboard")
    serve_parser.add_argument("--host", default=None)
    serve_parser.add_argument("--port", type=int, default=None)

    sub.add_parser("scan", help="Scan configured roots for git repos")
    sub.add_parser("refresh", help="Refresh all white-listed projects")

    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)

    if args.command is None:
        args.command = "serve"

    if args.command == "scan":
        count = scan_repositories()
        print(f"Discovered {count} repositories")
        return

    if args.command == "refresh":
        result = refresh_all()
        print(f"Refreshed {result['refreshed']} projects")
        return

    cfg = get_config()
    host = args.host or cfg.host
    port = args.port or cfg.port
    app = create_app()
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
