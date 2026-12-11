import os
import tempfile
from typing import Any

from dotenv import load_dotenv
from pydantic import computed_field
from pydantic_settings import BaseSettings
from sqlalchemy import URL

from build_info import load_build_info
from core.singleton_meta import SingletonMeta


BUILD_INFO = load_build_info()


def setup_service_environment():
    """
    Sets up the environment by loading environment variables from .env files.
    """
    if not os.path.exists(".env"):
        raise FileNotFoundError("The .env file is missing. Please create it with the required settings.")

    _ = load_dotenv(".env")
    if os.path.exists(".env_local"):
        _ = load_dotenv(".env_local", override=True)


# Publicly known JWT keys: the Settings default and the placeholder committed in server/.env
INSECURE_JWT_KEYS = {"supersecret", "CHANGE_ME"}
MIN_JWT_KEY_LENGTH = 32


def validate_jwt_key() -> None:
    """Refuse to serve with a JWT signing key anyone could know or brute force.

    Tokens are trusted without a database lookup, so whoever holds the key can
    mint a token for any user, super admins included.
    """
    jwt_key = Settings().JWT_KEY
    if not jwt_key or jwt_key in INSECURE_JWT_KEYS or len(jwt_key) < MIN_JWT_KEY_LENGTH:
        raise RuntimeError(
            f"JWT_KEY must be a random secret of at least {MIN_JWT_KEY_LENGTH} characters. "
            "Generate one with `python generate_encryption_key.py` or `openssl rand -base64 32`."
        )


class Settings(BaseSettings):
    INFRAKITCHEN_URL: str = ""  # e.g. https://infrakitchen.io
    # Comma-separated browser origins allowed to call the API cross-origin; empty keeps CORS off
    CORS_ALLOW_ORIGINS: str = ""
    # Database settings
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: str = "5432"
    POSTGRES_USER: str = "dev_user"
    POSTGRES_PASSWORD: str = "password"
    POSTGRES_DB: str = "infrakitchen"
    LOG_LEVEL: str = "INFO"
    DATABASE_DRIVER: str = "asyncpg"
    CACHE_DISABLED: str = "false"
    JWT_KEY: str = "supersecret"
    SESSION_EXPIRATION: str = "3600"
    # Local directory where workers unpack IaC tools (tofu/terraform) stored in the database
    TOOL_CACHE_DIR: str = os.path.join(tempfile.gettempdir(), "infrakitchen", "tools")
    # Provider cache shared by the tofu/terraform runs of the worker host, so `init` doesn't download every
    # provider again for each task. Keep the directory on local disk.
    TF_PLUGIN_CACHE_ENABLED: bool = True
    TF_PLUGIN_CACHE_DIR: str = os.path.join(tempfile.gettempdir(), "infrakitchen", "plugin-cache")
    # Task queue / worker settings
    WORKER_POLL_INTERVAL: float = 5.0  # seconds between polls when no task notification arrives
    WORKER_LEASE_SECONDS: int = 90  # how long a claimed task stays owned without a heartbeat
    WORKER_HEARTBEAT_SECONDS: int = 30  # how often a worker extends its lease and reports itself alive
    TASK_QUEUE_RETENTION_DAYS: int = 14  # finished queue rows older than this are purged
    TASK_QUEUE_CANCEL_DELAY_SECONDS: int = 5  # user actions wait this long in the queue so they can be cancelled
    # a drift check holds its resource and user actions wait for it, so a hung check is stopped after this
    DRIFT_CHECK_TIMEOUT_SECONDS: int = 900
    # drift checks running at once across all workers, so background checks never take every worker.
    # A soft limit: workers claiming at the same moment each see the same running count
    DRIFT_MAX_RUNNING_CHECKS: int = 2
    NOTIFICATION_DISPATCHERS: int = 4  # notification outbox items routed concurrently per API process
    NOTIFICATION_LEASE_SECONDS: int = 120  # a claimed outbox item is retried by another dispatcher after this
    NOTIFICATION_RETENTION_DAYS: int = 30  # in-app notifications older than this are purged
    WORKER_NAME: str = "task_worker"  # name the standalone worker registers with
    WORKER_IDLE_EXIT_SECONDS: int = 0  # exit after this long without work and an empty queue; 0 runs forever
    WORKER_TEMPLATE_ID: str = ""  # set on workers spawned on demand from a worker template
    WORKER_HOST: str = ""  # host the worker registers with, the hostname when empty; set to the instance name on spawn
    # On-demand workers
    WORKER_AUTOSCALER_INTERVAL_SECONDS: int = 15  # how often the scheduler reconciles on-demand workers
    WORKER_START_TIMEOUT_SECONDS: int = 600  # a spawned worker still pending after this is deleted
    WORKER_FAILED_RETENTION_SECONDS: int = 3600  # failed workers are kept this long for their logs, then deleted
    # Service image builds
    IMAGE_BUILD_NAMESPACE: str = ""  # default uses namespace infrakitchen runs in
    IMAGE_BUILD_BUILDKIT_IMAGE: str = "moby/buildkit:v0.23.2-rootless"
    IMAGE_BUILD_GIT_IMAGE: str = "alpine/git:2.49.1"
    IMAGE_BUILD_TIMEOUT_SECONDS: int = 3600
    IMAGE_BUILD_POLL_SECONDS: int = 5
    IMAGE_BUILD_START_TIMEOUT_SECONDS: int = 600
    IMAGE_BUILD_FAILED_RETENTION_SECONDS: int = 3600
    IMAGE_BUILD_STORAGE_LIMIT: str = "20Gi"
    # AI chat
    AI_CHAT_MAX_TOOL_ITERATIONS: int = 25  # model calls per user prompt
    AI_CHAT_TURN_TIMEOUT_SECONDS: int = 900  # a response running longer than this is stopped
    AI_CHAT_TOOL_TIMEOUT_SECONDS: int = 120  # one tool call
    AI_CHAT_MAX_TOOL_RESULT_CHARS: int = 40000  # longer tool results are truncated with a note to the model
    AI_CHAT_MAX_TOKENS: int = 64000  # output tokens per model call
    AI_CHAT_MAX_PARALLEL_TOOL_CALLS: int = 4
    AI_CHAT_MAX_ACTIVE_TURNS_PER_USER: int = 2
    AI_CHAT_MAX_INPUT_CHARS: int = 100000
    AI_CHAT_TURN_LEASE_SECONDS: int = 90  # a running response without a heartbeat for this long is marked interrupted
    AI_CHAT_HEARTBEAT_SECONDS: int = 20
    AI_CHAT_STREAM_FLUSH_MS: int = 100  # streamed text is sent to the browser in batches this often
    AI_CHAT_MAX_JSON_RETRIES: int = 2

    class ConfigDict:
        env_file = ".env"
        env_file_encoding = "utf-8"

    @computed_field
    def db_url(self) -> str | URL:
        return (
            f"postgresql+{self.DATABASE_DRIVER}://"
            f"{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )


class InfrakitchenConfig(metaclass=SingletonMeta):
    approval_flow: bool = True
    demo_mode: bool = False
    websocket: bool = True
    services: bool = False
    mcp: bool = False
    ai_chat: bool = False
    server_version: str = BUILD_INFO["version"]
    git_commit: str = BUILD_INFO["git_commit"]
    git_commit_short: str = BUILD_INFO["git_commit_short"]
    repository: str = BUILD_INFO["repository"]
    repository_url: str = BUILD_INFO["repository_url"]

    def __setattr__(self, name: str, value: Any, /) -> None:
        if not hasattr(self, name):
            raise AttributeError(f"Cannot add new attribute '{name}' to Configuration")
        super().__setattr__(name, value)

    def __repr__(self) -> str:
        return (
            f"InfrakitchenConfig("
            f"  approval_flow={self.approval_flow}, "
            f"  demo_mode={self.demo_mode}, "
            f"  websocket={self.websocket}, "
            f"  services={self.services}, "
            f"  server_version={self.server_version}, "
            f"  git_commit={self.git_commit}, "
            f"  repository_url={self.repository_url}, "
            f")"
        )

    def __str__(self) -> str:
        return self.__repr__()

    def to_dict(self) -> dict[str, Any]:
        return {
            "approval_flow": self.approval_flow,
            "demo_mode": self.demo_mode,
            "websocket": self.websocket,
            "server_version": self.server_version,
            "git_commit": self.git_commit,
            "git_commit_short": self.git_commit_short,
            "repository": self.repository,
            "repository_url": self.repository_url,
        }
