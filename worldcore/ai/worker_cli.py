"""Local command-line supervisor for the WORLDCORE AI task worker."""

from __future__ import annotations

import argparse
import json
import math
import time

from worldcore.ai.supervisor import TaskWorkerSupervisor
from worldcore.ai.worker import TaskWorker
from worldcore.app import create_app


def main() -> int:
    parser = argparse.ArgumentParser(prog="worldcore-worker")
    parser.add_argument("--database", default="data/worldcore.db")
    parser.add_argument("--once", action="store_true", help="process at most one queued task")
    parser.add_argument(
        "--workers", type=int, default=1,
        help="number of local worker threads (1-64)",
    )
    parser.add_argument(
        "--interval", type=float, default=2.0,
        help="idle polling interval in seconds",
    )
    parser.add_argument(
        "--request-timeout", type=float, default=60.0,
        help="maximum provider request duration in seconds",
    )
    parser.add_argument(
        "--lease-seconds", type=float, default=120.0,
        help="task lease duration; must exceed request timeout",
    )
    parser.add_argument(
        "--max-attempts", type=int, default=3,
        help="maximum claims across transient retries and lease recovery (1-100)",
    )
    parser.add_argument(
        "--max-running-per-scope", type=int, default=2,
        help="maximum simultaneous task claims per account or organization (1-64)",
    )
    parser.add_argument(
        "--retry-base-seconds", type=float, default=2.0,
        help="initial delay before retrying a transient provider failure",
    )
    parser.add_argument(
        "--retry-max-seconds", type=float, default=300.0,
        help="maximum exponential retry delay (0-86400 seconds)",
    )
    args = parser.parse_args()
    if isinstance(args.workers, bool) or not 1 <= args.workers <= 64:
        parser.error("--workers must be between 1 and 64")
    if not math.isfinite(args.interval) or args.interval <= 0 or args.interval > 3600:
        parser.error("--interval must be finite and between 0 and 3600 seconds")
    if not math.isfinite(args.request_timeout) or args.request_timeout <= 0:
        parser.error("--request-timeout must be a finite number greater than zero")
    if not 1 <= args.max_attempts <= 100:
        parser.error("--max-attempts must be between 1 and 100")
    if not 1 <= args.max_running_per_scope <= 64:
        parser.error("--max-running-per-scope must be between 1 and 64")
    if (
        not math.isfinite(args.retry_base_seconds)
        or args.retry_base_seconds < 0
        or args.retry_base_seconds > 86_400
    ):
        parser.error("--retry-base-seconds must be between 0 and 86400")
    if (
        not math.isfinite(args.retry_max_seconds)
        or args.retry_max_seconds < args.retry_base_seconds
        or args.retry_max_seconds > 86_400
    ):
        parser.error("--retry-max-seconds must be at least the base delay and at most 86400")
    if (
        not math.isfinite(args.lease_seconds)
        or args.lease_seconds <= args.request_timeout
        or args.lease_seconds > 2_592_000
    ):
        parser.error(
            "--lease-seconds must exceed --request-timeout and not exceed 30 days"
        )

    application = create_app(database_path=args.database)
    worker = TaskWorker(
        application.state.task_store,
        application.state.ai_orchestrator,
        request_timeout=args.request_timeout,
        lease_seconds=args.lease_seconds,
        max_attempts=args.max_attempts,
        max_running_per_scope=args.max_running_per_scope,
        retry_base_seconds=args.retry_base_seconds,
        retry_max_seconds=args.retry_max_seconds,
    )
    supervisor = TaskWorkerSupervisor(
        worker,
        workers=args.workers,
        poll_interval=args.interval,
    )
    try:
        if args.once:
            result = worker.run_once()
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0
        supervisor.start()
        while True:
            time.sleep(args.interval)
    except KeyboardInterrupt:
        return 0
    finally:
        supervisor.stop(timeout=args.request_timeout + args.interval + 5)
        worker.orchestrator.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
