from decimal import Decimal
import os
from pathlib import Path
import re
from urllib.parse import urlencode

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


PROJECT_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ENV_FILE = PROJECT_ROOT / ".env"
PROTECTED_ORIGINAL_DB_PATH = (PROJECT_ROOT / "video_generator.db").resolve()
PROTECTED_BACKUP_DIR = (PROJECT_ROOT / "backups").resolve()
ALEMBIC_PLACEHOLDER_URL = "driver://user:pass@localhost/dbname"

_EXTENDED_WIN_SQLITE_PREFIX_RE = re.compile(
    r"^(?P<driver>sqlite(?:\+[A-Za-z0-9_]+)?):///(?P<prefix>(?:\\\\\?\\|//\?/))(?P<rest>.+)$",
    re.IGNORECASE,
)
_LEADING_SLASH_WIN_DRIVE_RE = re.compile(r"^/[A-Za-z]:[/\\]")
_WIN_DRIVE_RELATIVE_RE = re.compile(r"^[A-Za-z]:(?![/\\])")
_ROOT_BACKUP_MARKERS = (".pre-", ".pre_", "_pre_", "_backup", "-backup", ".backup")


class DatabaseConfigurationError(RuntimeError):
    """Raised when DATABASE_URL is missing, ambiguous, inconsistent, or protected."""


def _norm_path_key(path: Path) -> str:
    return os.path.normcase(str(path.resolve()))


def _is_same_existing_file(path_a: Path, path_b: Path) -> bool:
    try:
        return path_a.exists() and path_b.exists() and os.path.samefile(path_a, path_b)
    except OSError:
        return False


def _is_under_directory(path: Path, directory: Path) -> bool:
    norm_path = _norm_path_key(path)
    norm_dir = _norm_path_key(directory)
    if norm_path == norm_dir:
        return True
    sep = os.sep
    prefix = norm_dir if norm_dir.endswith(sep) else f"{norm_dir}{sep}"
    return norm_path.startswith(prefix)


def _is_root_level_backup_path(resolved: Path) -> bool:
    if _norm_path_key(resolved.parent) != _norm_path_key(PROJECT_ROOT):
        return False
    name = resolved.name.lower()
    if name.endswith(".bak") or ".bak." in name:
        return True
    if name.startswith("video_generator") and any(marker in name for marker in _ROOT_BACKUP_MARKERS):
        return True
    return False


def _is_protected_original_path(resolved: Path) -> bool:
    if _norm_path_key(resolved) == _norm_path_key(PROTECTED_ORIGINAL_DB_PATH):
        return True
    return _is_same_existing_file(resolved, PROTECTED_ORIGINAL_DB_PATH)


def _is_hardlink_to_protected_backup(resolved: Path) -> bool:
    if not resolved.exists():
        return False
    try:
        for entry in PROJECT_ROOT.iterdir():
            if entry.is_file() and _is_root_level_backup_path(entry.resolve()):
                if _is_same_existing_file(resolved, entry):
                    return True
    except OSError:
        pass
    if PROTECTED_BACKUP_DIR.is_dir():
        try:
            for entry in PROTECTED_BACKUP_DIR.rglob("*"):
                if entry.is_file() and _is_same_existing_file(resolved, entry):
                    return True
        except OSError:
            pass
    return False


def is_protected_sqlite_path(path: Path) -> bool:
    """Return True if path resolves to the protected original DB or any protected backup."""
    resolved = path.resolve()
    if _is_protected_original_path(resolved):
        return True
    if _is_under_directory(resolved, PROTECTED_BACKUP_DIR):
        return True
    if _is_root_level_backup_path(resolved):
        return True
    if _is_hardlink_to_protected_backup(resolved):
        return True
    return False


def canonical_database_comparison_key(resolved_url: str) -> str:
    """Return a canonical comparison key for verifying URL target equality.

    Normalizes SQLite filesystem path casing on case-insensitive platforms
    (such as Windows) while keeping non-SQLite URLs exact.
    """
    parsed = make_url(resolved_url)
    if parsed.get_backend_name() == "sqlite":
        driver = parsed.drivername.lower()
        if parsed.database == ":memory:":
            return f"{driver}:///:memory:"
        if parsed.database:
            norm_path = os.path.normcase(str(Path(parsed.database)))
            query_part = f"?{urlencode(parsed.query, doseq=True)}" if parsed.query else ""
            return f"{driver}:///{norm_path}{query_part}"
    return resolved_url


def _extract_extended_windows_sqlite_parts(cleaned: str) -> tuple[str, str, str] | None:
    """Parse ``sqlite:///\\\\?\\<path>`` before SQLAlchemy splits on ``?``."""
    match = _EXTENDED_WIN_SQLITE_PREFIX_RE.match(cleaned)
    if not match:
        return None
    driver = match.group("driver")
    rest = match.group("rest")
    if "?" in rest:
        raw_path, raw_query = rest.split("?", 1)
    else:
        raw_path, raw_query = rest, ""
    if raw_path.upper().startswith(("UNC\\", "UNC/")):
        raise DatabaseConfigurationError(
            f"Unsupported UNC SQLite DATABASE_URL '{cleaned}'. "
            "Provide a local file-backed SQLite path or PostgreSQL URL."
        )
    return driver, raw_path, raw_query


def resolve_database_url(
    raw_url: str | None,
    *,
    base_dir: Path | None = None,
    allow_memory: bool = False,
) -> str:
    """Validate and canonicalize a database URL.

    - Rejects missing, blank, or placeholder URLs.
    - Rejects malformed SQLite URLs (unexpected host/port/credentials, URI mode,
      ``file:`` prefixes, percent-encoded paths, UNC paths, 4-slash Windows
      drive paths, and Windows drive-relative paths).
    - Permits ``:memory:`` only when ``allow_memory=True`` and the URL
      explicitly specifies ``:memory:``.
    - Resolves relative file-backed SQLite paths against PROJECT_ROOT (or
      ``base_dir``) into absolute canonical ``<driver>:///...`` URLs.
    - Rejects the protected original database (``video_generator.db``) and all
      protected backup artifacts (under ``backups/`` or root-level backups),
      including hardlinks.
    """
    cleaned = (raw_url or "").strip()
    if not cleaned or cleaned == ALEMBIC_PLACEHOLDER_URL:
        raise DatabaseConfigurationError(
            "DATABASE_URL is not configured. Set DATABASE_URL explicitly to a "
            "non-protected database target (for example, "
            f"sqlite:///{(PROJECT_ROOT / 'video_generator_dev.db').as_posix()} "
            "or a PostgreSQL URL). Refusing to fall back to protected "
            "video_generator.db."
        )

    extended_parts = _extract_extended_windows_sqlite_parts(cleaned)
    if extended_parts is not None:
        ext_driver, ext_path, ext_query = extended_parts
        rebuilt = f"{ext_driver}:///{ext_path}"
        if ext_query:
            rebuilt = f"{rebuilt}?{ext_query}"
        cleaned = rebuilt

    try:
        parsed = make_url(cleaned)
    except ArgumentError as exc:
        raise DatabaseConfigurationError(
            f"Invalid DATABASE_URL '{cleaned}': {exc}. "
            "Provide a valid SQLAlchemy database URL."
        ) from exc

    backend_name = parsed.get_backend_name()
    if backend_name == "sqlite":
        if parsed.host or parsed.port is not None or parsed.username or parsed.password:
            raise DatabaseConfigurationError(
                f"Malformed SQLite DATABASE_URL '{cleaned}': SQLite URLs must not "
                "specify a host, port, or credentials (use 'sqlite:///path/to/db.sqlite')."
            )

        query_keys_lower = {k.lower() for k in parsed.query.keys()}
        if "uri" in query_keys_lower:
            raise DatabaseConfigurationError(
                f"SQLite URI mode is not permitted in DATABASE_URL '{cleaned}'. "
                "Provide a plain file-backed SQLite path."
            )

        database = parsed.database
        if database == ":memory:":
            if allow_memory:
                return f"{parsed.drivername}:///:memory:"
            raise DatabaseConfigurationError(
                f"Ambiguous or non-persistent SQLite DATABASE_URL '{cleaned}'. "
                "Provide an explicit file-backed SQLite path or PostgreSQL URL."
            )

        if database in (None, ""):
            raise DatabaseConfigurationError(
                f"Ambiguous or non-persistent SQLite DATABASE_URL '{cleaned}'. "
                "Provide an explicit file-backed SQLite path or PostgreSQL URL."
            )

        if database.lower().startswith("file:"):
            raise DatabaseConfigurationError(
                f"SQLite file: URI paths are not permitted in DATABASE_URL '{cleaned}'. "
                "Provide a plain file-backed SQLite path."
            )

        if "%" in database:
            raise DatabaseConfigurationError(
                f"Percent-encoded SQLite paths are not permitted in DATABASE_URL '{cleaned}'. "
                "Provide a plain unencoded file-backed SQLite path."
            )

        if database.startswith(("\\\\", "//")) and not database.startswith(("\\\\.\\", "//./")):
            raise DatabaseConfigurationError(
                f"Unsupported UNC SQLite DATABASE_URL '{cleaned}'. "
                "Provide a local file-backed SQLite path or PostgreSQL URL."
            )

        if _LEADING_SLASH_WIN_DRIVE_RE.match(database):
            raise DatabaseConfigurationError(
                f"Malformed Windows SQLite DATABASE_URL '{cleaned}': "
                "use three slashes before a Windows drive letter (for example, sqlite:///C:/path/to/db.sqlite)."
            )

        if _WIN_DRIVE_RELATIVE_RE.match(database):
            raise DatabaseConfigurationError(
                f"Ambiguous Windows drive-relative SQLite DATABASE_URL '{cleaned}'. "
                "Provide an explicit absolute path (sqlite:///C:/...) or project-relative path (sqlite:///./...)."
            )

        if os.name == "nt" and database.startswith("/") and not database.startswith("//./"):
            raise DatabaseConfigurationError(
                f"Ambiguous Windows root-relative SQLite DATABASE_URL '{cleaned}'. "
                "Include an explicit drive letter (for example, sqlite:///C:/path/to/db.sqlite)."
            )

        db_path = Path(database).expanduser()
        if not db_path.is_absolute():
            anchor = (base_dir or PROJECT_ROOT).resolve()
            resolved = (anchor / db_path).resolve()
        else:
            resolved = db_path.resolve()

        if _is_protected_original_path(resolved):
            raise DatabaseConfigurationError(
                f"Refusing to connect to protected original database: {resolved}. "
                "Set DATABASE_URL explicitly to a non-protected database target "
                "(for example, video_generator_dev.db or an isolated temporary path)."
            )
        if is_protected_sqlite_path(resolved):
            raise DatabaseConfigurationError(
                f"Refusing to connect to protected backup path: {resolved}. "
                "Backups are strictly read-only. Set DATABASE_URL "
                "to a non-protected database target."
            )

        canonical = f"{parsed.drivername}:///{resolved.as_posix()}"
        if parsed.query:
            canonical = f"{canonical}?{urlencode(parsed.query, doseq=True)}"
        return canonical

    if not parsed.database:
        raise DatabaseConfigurationError(
            f"Ambiguous DATABASE_URL for backend '{backend_name}': missing database name."
        )

    return cleaned


def resolve_and_verify_alembic_database_url(
    *,
    config_url: str | None,
    settings_url: str | None,
    env_url: str | None = None,
    base_dir: Path | None = None,
) -> str:
    """Resolve and cross-check Alembic, application settings, and environment URLs.

    Fails safely if no explicit target is configured, if any target points to a
    protected database, or if configured targets disagree.
    """
    raw_candidates: dict[str, str] = {}

    if env_url is not None:
        stripped_env = env_url.strip()
        if not stripped_env:
            raise DatabaseConfigurationError(
                "DATABASE_URL environment variable is set but empty. "
                "Provide an explicit non-protected database URL."
            )
        raw_candidates["environment DATABASE_URL"] = stripped_env

    if settings_url is not None and settings_url.strip():
        raw_candidates["application settings.DATABASE_URL"] = settings_url.strip()

    if config_url is not None:
        stripped_cfg = config_url.strip()
        if stripped_cfg and stripped_cfg != ALEMBIC_PLACEHOLDER_URL:
            raw_candidates["alembic sqlalchemy.url"] = stripped_cfg

    if not raw_candidates:
        raise DatabaseConfigurationError(
            "No explicit database target configured for Alembic. Set DATABASE_URL "
            "explicitly to a non-protected database target before running Alembic."
        )

    if "application settings.DATABASE_URL" not in raw_candidates:
        raise DatabaseConfigurationError(
            "Application settings.DATABASE_URL is empty while another database URL "
            "source was provided. Set DATABASE_URL consistently so application "
            "configuration and Alembic target the same database."
        )

    resolved_by_source = {
        source: resolve_database_url(url, base_dir=base_dir, allow_memory=False)
        for source, url in raw_candidates.items()
    }
    comparison_keys = {
        canonical_database_comparison_key(resolved)
        for resolved in resolved_by_source.values()
    }
    if len(comparison_keys) > 1:
        details = "; ".join(
            f"{source} -> {resolved}"
            for source, resolved in resolved_by_source.items()
        )
        raise DatabaseConfigurationError(
            "Database target mismatch between configuration sources: "
            f"{details}. Ensure environment DATABASE_URL, settings.DATABASE_URL, "
            "and Alembic sqlalchemy.url resolve to the exact same database."
        )

    return resolved_by_source["application settings.DATABASE_URL"]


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
    # Sarvam AI (Optional native Indic / Odia TTS)
    # =========================================================

    SARVAM_API_KEY: str = ""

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
    MAIL_FROM_NAME: str = "TRELON"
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

    # Welcome bonus credits for new users in microcredits (1 credit = 100 microcredits; 15 credits = 1_500). Set to 0 to disable.
    WELCOME_CREDITS_MICROCREDITS: int = 0

    # =========================================================
    # Razorpay Payment Gateway
    # =========================================================

    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = Field(
        default="",
        repr=False,
        description="Razorpay API Key Secret; never expose to clients.",
    )
    RAZORPAY_WEBHOOK_SECRET: str = Field(
        default="",
        repr=False,
        description="Razorpay Webhook signing secret for X-Razorpay-Signature verification.",
    )
    RAZORPAY_API_BASE_URL: str = "https://api.razorpay.com/v1"
    RAZORPAY_USD_TO_INR_RATE: Decimal = Field(
        default=Decimal("86.00"),
        gt=0,
        description="Server-side USD-to-INR conversion rate for INR (UPI / Netbanking / Cards) checkout.",
    )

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
        default="",
        description=(
            "Explicit database connection URL for the API, worker, and Alembic. "
            "Must be set explicitly; protected video_generator.db is refused."
        ),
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
        env_file=PROJECT_ENV_FILE,
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


settings = Settings()
