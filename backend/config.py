from decimal import Decimal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Application configuration.

    Values are loaded from environment variables
    and the .env file.
    """

    # =========================================================
    # Groq / LLM
    # =========================================================

    GROQ_API_KEY: str = ""

    GROQ_MODEL: str = (
        "openai/gpt-oss-120b"
    )

    # =========================================================
    # Hugging Face
    # =========================================================

    HF_TOKEN: str = ""

    HF_VIDEO_PROVIDER: str = "fal-ai"

    HF_VIDEO_MODEL: str = (
        "Wan-AI/Wan2.2-T2V-5B"
    )

    # =========================================================
    # fal.ai
    # =========================================================

    FAL_KEY: str = ""
    FAL_SEEDANCE_25_ENABLED: bool = False
    FAL_VEO_31_FAST_ENABLED: bool = False

    # =========================================================
    # HeyGen
    # =========================================================

    HEYGEN_API_KEY: str = ""
    HEYGEN_API_URL: str = "https://api.heygen.com"

    # =========================================================
    # Azure Speech / TTS
    # =========================================================

    AZURE_SPEECH_KEY: str = ""
    AZURE_SPEECH_REGION: str = ""
    AZURE_SPEECH_VOICE: str = (
        "en-IN-AnanyaNeural"
    )

    # =========================================================
    # Video Provider
    # =========================================================

    VIDEO_PROVIDER: str = "huggingface"

    # =========================================================
    # Authentication / JWT
    # =========================================================

    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # =========================================================
    # Gmail SMTP / Password recovery
    # =========================================================

    MAIL_PROVIDER: str = "gmail"
    MAIL_HOST: str = "smtp.gmail.com"
    MAIL_PORT: int = 587
    MAIL_USERNAME: str = ""
    MAIL_PASSWORD: str = Field(
        default="",
        repr=False,
        description="Gmail App Password; do not use the normal Gmail password.",
    )
    MAIL_FROM_EMAIL: str = ""
    MAIL_FROM_NAME: str = "PRISMXP"
    MAIL_USE_TLS: bool = True

    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 20
    PASSWORD_RESET_BASE_URL: str = "http://localhost:3000"

    # =========================================================
    # OAuth / External Providers
    # =========================================================

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    APPLE_CLIENT_ID: str = ""
    APPLE_TEAM_ID: str = ""
    APPLE_KEY_ID: str = ""
    APPLE_PRIVATE_KEY: str = ""

    # Welcome bonus credits for new users in microcredits (1 credit = 100 microcredits; 100 credits = 10_000). Set to 0 to disable.
    WELCOME_CREDITS_MICROCREDITS: int = 0

    # =========================================================
    # Application
    # =========================================================

    OUTPUT_DIR: str = "outputs"

    DEFAULT_VIDEO_DURATION: int = Field(
        default=5,
        gt=0,
    )
    VIDEO_GENERATION_TIMEOUT_SECONDS: int = Field(
        default=900,
        gt=0,
        description="Timeout threshold in seconds for video generation jobs.",
    )
    VIDEO_MAX_JOB_COST_USD: float = Field(default=5.0, gt=0)
    VIDEO_MAX_USER_MONTHLY_COST_USD: float = Field(default=20.0, gt=0)

    TARGET_GROSS_MARGIN: Decimal = Field(
        default=Decimal("0.50"),
        ge=0,
        lt=1,
        description="Target gross margin for customer pricing (0.0 <= margin < 1.0).",
    )

    DATABASE_URL: str = Field(
        default="sqlite:///./video_generator.db",
        description="Database connection URL for the API and worker processes.",
    )

    WORKER_POLL_INTERVAL_SECONDS: float = Field(
        default=2.0,
        gt=0,
        description="Seconds between queue checks by the worker loop.",
    )

    # =========================================================
    # Environment configuration
    # =========================================================

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
