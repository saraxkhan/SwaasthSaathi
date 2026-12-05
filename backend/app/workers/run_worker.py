"""Standalone APScheduler worker entrypoint for Docker/Render deployments."""
import signal
import sys
import time

from app.database import init_db
from app.workers.scheduler import start_scheduler, stop_scheduler


def main() -> None:
    init_db()
    start_scheduler()

    def _shutdown(_sig, _frame):
        stop_scheduler()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)
    while True:
        time.sleep(30)


if __name__ == "__main__":
    main()
