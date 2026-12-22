import logging
import threading
import time

from sqlalchemy.orm import Session

from backend.config import settings
from backend.worker import VideoWorker


logger = logging.getLogger(__name__)


class WorkerLoop:
    """
    Background loop responsible for continuously
    processing queued video-generation jobs.

    The loop:
    - Checks the database for queued jobs
    - Processes one job
    - Waits when no job exists
    - Continues until stopped
    """

    def __init__(
        self,
        db: Session | None = None,
        db_factory=None,
        video_worker: VideoWorker | None = None,
        poll_interval: float | None = None,
    ):
        if db is None and db_factory is None:
            raise ValueError(
                "Database session is required."
            )

        effective_poll_interval = (
            float(settings.WORKER_POLL_INTERVAL_SECONDS)
            if poll_interval is None
            else float(poll_interval)
        )

        if effective_poll_interval < 0:
            raise ValueError(
                "poll_interval cannot be negative."
            )

        self.db = db
        self.db_factory = db_factory

        if video_worker is not None:
            self.worker = video_worker
        elif db_factory is not None:
            self.worker = VideoWorker(db_factory=db_factory)
        else:
            self.worker = VideoWorker(db=db)

        self.poll_interval = effective_poll_interval

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

        logger.info(
            "WorkerLoop initialized "
            "(poll_interval=%s)",
            self.poll_interval,
        )

    def run_once(self):
        """
        Process one queued job.

        Returns:
            VideoJob if a job was processed.
            None if no queued job exists.
        """

        return self.worker.process_next()

    def start(self):
        """
        Start the worker loop in a dedicated thread.
        """

        if self._thread is not None and self._thread.is_alive():
            return self._thread

        try:
            self.worker.recover_stale_jobs()
        except Exception:
            logger.exception("Error running startup stale job recovery.")

        if hasattr(self.worker, "process_due_subscriptions"):
            try:
                self.worker.process_due_subscriptions()
            except Exception:
                logger.exception(
                    "Error running startup subscription lifecycle sweep."
                )

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self.run_forever,
            name="video-worker-loop",
            daemon=True,
        )
        self._thread.start()
        return self._thread

    def join(self, timeout: float | None = None):
        """
        Join the worker thread if it was started.
        """

        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def run_forever(self):
        """
        Continuously process queued jobs.

        The loop runs until stop() is called.
        """

        logger.info(
            "Worker loop started."
        )
        last_recovery_time = time.monotonic()

        while not self._stop_event.is_set():

            try:
                now_mono = time.monotonic()
                if now_mono - last_recovery_time >= 60.0:
                    last_recovery_time = now_mono
                    try:
                        self.worker.recover_stale_jobs()
                    except Exception:
                        logger.exception("Error during periodic job recovery.")
                    if hasattr(self.worker, "process_due_subscriptions"):
                        try:
                            self.worker.process_due_subscriptions()
                        except Exception:
                            logger.exception(
                                "Error during periodic subscription lifecycle sweep."
                            )

                job = self.run_once()

                if job is None:

                    logger.debug(
                        "No queued jobs found."
                    )

                    self._stop_event.wait(
                        self.poll_interval
                    )

            except Exception:

                logger.exception(
                    "Unexpected error in worker loop."
                )

                self._stop_event.wait(
                    self.poll_interval
                )

        logger.info(
            "Worker loop stopped."
        )

    def stop(self) -> bool:
        """
        Request the worker loop to stop.

        Returns True when the worker thread has stopped (or was never started),
        or False if the thread is still alive after the bounded join timeout.
        """

        logger.info(
            "Stopping worker loop..."
        )

        self._stop_event.set()
        self.join(timeout=5.0)
        if self._thread is not None and self._thread.is_alive():
            logger.warning(
                "Worker loop thread did not exit within 5.0s shutdown timeout."
            )
            return False
        return True

    @property
    def is_running(self) -> bool:
        """
        Return whether the worker loop is currently running.
        """

        return not self._stop_event.is_set()