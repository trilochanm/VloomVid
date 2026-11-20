class APIError(Exception):
    """
    Base exception for API-level errors.
    """

    def __init__(
        self,
        message: str,
        status_code: int = 400,
    ):
        self.message = message
        self.status_code = status_code

        super().__init__(message)


class JobNotFoundError(APIError):
    """
    Raised when a requested video job does not exist.
    """

    def __init__(
        self,
        job_id: str,
    ):
        super().__init__(
            message=f"Video job not found: {job_id}",
            status_code=404,
        )


class VideoConcurrencyLimitExceeded(ValueError):
    """
    Raised when a user exceeds their allowed maximum simultaneous active video jobs.
    """

    def __init__(
        self,
        concurrency_limit: int,
        message: str | None = None,
    ):
        self.concurrency_limit = concurrency_limit
        if not message:
            message = (
                f"You have reached your limit of {concurrency_limit} active video generation(s). "
                "Please wait for an active job to finish or upgrade your plan."
            )
        super().__init__(message)
