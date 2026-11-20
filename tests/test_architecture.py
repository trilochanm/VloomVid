from backend.config import settings
from backend.providers.base import VideoProvider
from backend.providers.huggingface import (
    HuggingFaceVideoProvider,
)


print("================================")
print("ARCHITECTURE TEST")
print("================================")

print(
    f"Video provider: "
    f"{settings.VIDEO_PROVIDER}"
)

print(
    f"Video model: "
    f"{settings.HF_VIDEO_MODEL}"
)

print(
    f"HF provider: "
    f"{settings.HF_VIDEO_PROVIDER}"
)

assert issubclass(
    HuggingFaceVideoProvider,
    VideoProvider,
)

print()
print("Provider interface: OK")
print("Configuration: OK")
print("Architecture: OK")