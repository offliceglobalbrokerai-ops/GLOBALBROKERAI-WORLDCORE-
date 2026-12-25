"""Local command-line supervisor for the WORLDCORE AI task worker."""

from __future__ import annotations

import argparse
import json
import time

from worldcore.ai.worker import TaskWorker
from worldcore.app import create_app


def main() -> int:
    parser = argparse.ArgumentParser(prog="worldcore-worker")
    parser.add_argument("--database", default="data/worldcore.db")
    parser.add_argument("--once", action="store_true", help="process at most one queued task")
    parser.add_argument("--interval", type=float, default=2.0, help="idle polling interval in seconds")
    parser.add_argument(
        "--lease-timeout-seconds", type=int, default=900,
        help="requeue worker claims older than this age at startup",
    )
    args = parser.parse_args()
    if args.interval <= 0:
        parser.error("--interval must be greater than zero")
    if not 1 <= args.lease_timeout_seconds <= 604800:
        parser.error("--lease-timeout-seconds must be between 1 and 604800")

    application = create_app(database_path=args.database)
    worker = TaskWorker(
        application.state.task_store, application.state.ai_orchestrator,
        lease_timeout_seconds=args.lease_timeout_seconds,
    )
    recovered = worker.recover_stale_tasks(args.lease_timeout_seconds)
    if recovered:
        print(json.dumps({"recovered_stale_tasks": recovered}), flush=True)
    try:
        if args.once:
            result = worker.run_once()
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0
        while True:
            result = worker.run_once()
            if result is not None:
                print(json.dumps(result, sort_keys=True), flush=True)
            else:
                time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
