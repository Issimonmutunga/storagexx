"""Start the storagexx Discovery site: ``python -m storagexx.web [--port 8000]``."""

from __future__ import annotations

import argparse

import uvicorn

from storagexx.web.app import create_app


def main() -> None:
    p = argparse.ArgumentParser(description="storagexx Discovery site")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", default="runs/discovery.sqlite")
    p.add_argument("--no-autostart", action="store_true", help="do not start training on launch")
    args = p.parse_args()
    app = create_app(args.db, autostart=not args.no_autostart)
    print(f"storagexx Discovery: http://{args.host}:{args.port}  (data: {args.db})")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
