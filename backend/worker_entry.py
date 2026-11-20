import logging
import signal
import threading

from backend.config import settings
from backend.database.connection import SessionLocal, init_db
from backend.worker import VideoWorker
from backend.worker_loop import WorkerLoop

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    init_db()

    db = SessionLocal()
    worker = VideoWorker(db=db)
    loop = WorkerLoop(
        db=db,
        video_worker=worker,
        poll_interval=settings.WORKER_POLL_INTERVAL_SECONDS,
    )

    shutdown_event = threading.Event()

    def shutdown_handler(signum, frame):
        logger.warning("Received signal %s; stopping worker loop.", signum)
        loop.stop()
        shutdown_event.set()

    signal.signal(signal.SIGINT, shutdown_handler)
    signal.signal(signal.SIGTERM, shutdown_handler)

    loop.start()
    logger.info("Worker started on poll interval %.2fs.", loop.poll_interval)

    try:
        while not shutdown_event.is_set():
            shutdown_event.wait(0.25)
    finally:
        loop.stop()
        db.close()
        logger.info("Worker shutdown complete.")


if __name__ == "__main__":
    main()
