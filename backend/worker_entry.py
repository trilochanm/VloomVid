import logging
import signal
import threading

from backend.config import settings
from backend.database.connection import SessionLocal, reset_engine
from backend.worker import VideoWorker
from backend.worker_loop import WorkerLoop

logger = logging.getLogger(__name__)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    loop = None
    try:
        worker = VideoWorker(db_factory=SessionLocal)
        loop = WorkerLoop(
            db_factory=SessionLocal,
            video_worker=worker,
            poll_interval=settings.WORKER_POLL_INTERVAL_SECONDS,
        )

        shutdown_event = threading.Event()

        def shutdown_handler(signum, frame):
            shutdown_event.set()

        signal.signal(signal.SIGINT, shutdown_handler)
        signal.signal(signal.SIGTERM, shutdown_handler)

        loop.start()
        logger.info("Worker started on poll interval %.2fs.", loop.poll_interval)

        while not shutdown_event.is_set():
            shutdown_event.wait(0.25)
    finally:
        should_reset_engine = True
        try:
            if loop is not None:
                if loop.stop() is False:
                    should_reset_engine = False
                    logger.warning(
                        "Skipping engine reset because worker thread is still alive."
                    )
        finally:
            if should_reset_engine:
                reset_engine()
        logger.info("Worker shutdown complete.")


if __name__ == "__main__":
    main()
