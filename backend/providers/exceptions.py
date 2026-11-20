class VideoProviderError(Exception):
    """Base exception for video provider errors."""


class VideoProviderQuotaError(VideoProviderError):
    """Provider quota or payment limit has been exceeded."""


class VideoProviderTimeoutError(VideoProviderError):
    """Video provider request timed out."""


class VideoProviderUnavailableError(VideoProviderError):
    """Video provider is temporarily unavailable."""