"""Developer and operator entry points for the isolated laboratory."""

import argparse
import json
import logging
import os
from pathlib import Path

import uvicorn

from .bootstrap import bootstrap
from .db import connect
from .ingestion import resolve, run_ingestion
from .objects import Objects
from .sources import create_source_app


def main():
    parser = argparse.ArgumentParser(prog="python -m ekp")
    commands = parser.add_subparsers(dest="command", required=True)
    source = commands.add_parser("source")
    source.add_argument("--phase", choices=("base", "updated"), default=os.environ.get("EKP_PHASE", "base"))
    source.add_argument("--host", default="127.0.0.1")
    source.add_argument("--port", type=int, default=int(os.environ.get("EKP_SOURCE_PORT", "8766")))
    api = commands.add_parser("serve")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=int(os.environ.get("EKP_API_PORT", "8765")))
    commands.add_parser("bootstrap")
    commands.add_parser("ingest")
    review = commands.add_parser("review")
    review.add_argument("source", type=int)
    decision = review.add_mutually_exclusive_group(required=True)
    decision.add_argument("--order")
    decision.add_argument("--dismiss", action="store_true")
    for name in ("backup", "restore", "verify-backup"):
        commands.add_parser(name).add_argument("directory", type=Path)
    commands.add_parser("export").add_argument("directory", type=Path)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args.command == "source":
        uvicorn.run(create_source_app(args.phase), host=args.host, port=args.port, access_log=False)
    elif args.command == "serve":
        uvicorn.run("ekp.api:app", host=args.host, port=args.port, access_log=False)
    elif args.command == "bootstrap":
        bootstrap()
    elif args.command in ("ingest", "review"):
        with connect("WRITE") as db:
            result = (run_ingestion(db, Objects("WRITE"), os.environ["EKP_SOURCE_URL"])
                      if args.command == "ingest" else resolve(db, Objects("WRITE"), args.source, args.order))
        print(json.dumps(result, sort_keys=True))
        if result["state"] == "failed":
            raise SystemExit(1)
    elif args.command == "export":
        from .fixtures import export
        print(json.dumps(export(args.directory), sort_keys=True))
    else:
        from . import recovery
        operation = {"backup": recovery.backup, "restore": recovery.restore, "verify-backup": recovery.verify}
        print(json.dumps(operation[args.command](args.directory), sort_keys=True))


if __name__ == "__main__":
    main()
