"""
Application configuration via Pydantic Settings.

All values are read from environment variables (or .env file).
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Any
from urllib.parse import urlsplit

from pydantic import model_validator, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )
    
    # -- App -------------------------------------------------------------------
    APP_NAME: str = "Site Studio"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False

    @field_validator("DEBUG", mode="before")
    @classmethod
    def parse_debug(cls, v: Any) -> bool:
        if isinstance(v, str):
            clean = v.strip().lower()
            if clean in ("release", "production", "prod", "false", "0", "no", "off"):
                return False
            if clean in ("debug", "development", "dev", "true", "1", "yes", "on"):
                return True
        return bool(v)
    ENVIRONMENT: str = "development"  # development | staging | production

    @field_validator("ENVIRONMENT", mode="before")
    @classmethod
    def normalize_environment(cls, value: Any) -> str:
        return str(value or "development").strip().lower()

    TEMPLATE_DOWNLOADS_FREE: bool = False

    # -- Database --------------------------------------------------------------
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/ai_site_studio"
    # Separate data plane for customers, products, and orders belonging to generated shops.
    # Deliberately has no fallback to DATABASE_URL: shop data must never enter the Studio DB.
    COMMERCE_DATABASE_URL: str = ""
    # Dedicated PostgreSQL database for user-generated projects & templates (dark-glade-72449628)
    # Configure only through the deployment environment. Never commit shared credentials.
    USER_PROJECTS_DATABASE_URL: str = ""

    # -- Redis -----------------------------------------------------------------
    REDIS_URL: str = "redis://localhost:6379/0"
    TRUSTED_PROXY_IPS: str = ""

    # -- Security --------------------------------------------------------------
    SECRET_KEY: str = "change-me-in-production-must-be-at-least-32-characters"
    OLD_SECRET_KEYS: str = ""  # Comma-separated list of older keys for token rotation
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    @model_validator(mode="after")
    def validate_secrets(self) -> "Settings":
        if self.ENVIRONMENT not in ("development", "local", "test"):
            if (
                self.SECRET_KEY == "change-me-in-production-must-be-at-least-32-characters"
                or len(self.SECRET_KEY) < 32
            ):
                raise ValueError("Insecure SECRET_KEY configured in a non-local environment.")
            database_password = urlsplit(self.DATABASE_URL).password
            if database_password and database_password.strip().lower() in {
                "postgres", "password", "changeme", "change-me", "admin"
            }:
                raise ValueError("A default or commonly-used database password is not allowed in a non-local environment.")
            if (
                self.USER_WORKLOAD_MODE == "remote_oracle"
                and (
                    not self.USER_WORKLOAD_SYNC_SECRET
                    or self.USER_WORKLOAD_SYNC_SECRET == "oracle-workload-sync-secret-change-in-production"
                    or len(self.USER_WORKLOAD_SYNC_SECRET) < 16
                )
            ):
                raise ValueError("Insecure USER_WORKLOAD_SYNC_SECRET configured for remote_oracle mode.")
        return self

    @model_validator(mode="after")
    def validate_database_url(self) -> "Settings":
        if self.DATABASE_URL.startswith("postgres://"):
            self.DATABASE_URL = self.DATABASE_URL.replace("postgres://", "postgresql+asyncpg://", 1)
        elif self.DATABASE_URL.startswith("postgresql://") and not self.DATABASE_URL.startswith("postgresql+asyncpg://"):
            self.DATABASE_URL = self.DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)
        return self

    @model_validator(mode="after")
    def validate_commerce_database_url(self) -> "Settings":
        if self.COMMERCE_DATABASE_URL.startswith("postgres://"):
            self.COMMERCE_DATABASE_URL = self.COMMERCE_DATABASE_URL.replace("postgres://", "postgresql+asyncpg://", 1)
        elif self.COMMERCE_DATABASE_URL.startswith("postgresql://") and not self.COMMERCE_DATABASE_URL.startswith("postgresql+asyncpg://"):
            self.COMMERCE_DATABASE_URL = self.COMMERCE_DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://", 1)
        if self.COMMERCE_DATABASE_URL and self.COMMERCE_DATABASE_URL == self.DATABASE_URL:
            raise ValueError("COMMERCE_DATABASE_URL must point to a separate database from DATABASE_URL.")
        return self

    @model_validator(mode="after")
    def validate_storage_backend(self) -> "Settings":
        """Fail fast on storage misconfiguration in production (F-38)."""
        backend = (self.STORAGE_BACKEND or "postgres").strip().lower()
        if backend not in {"postgres", "r2", "cloudflare_r2", "s3", "aws_s3"}:
            raise ValueError(f"Unsupported STORAGE_BACKEND: {backend}")
        if self.ENVIRONMENT not in ("development", "local", "test"):
            if backend in ("r2", "cloudflare_r2"):
                if not (self.R2_ACCESS_KEY_ID and self.R2_SECRET_ACCESS_KEY and self.R2_ACCOUNT_ID):
                    raise ValueError("Cloudflare R2 is configured as STORAGE_BACKEND but R2 credentials are incomplete.")
            elif backend in ("s3", "aws_s3"):
                if not (self.AWS_ACCESS_KEY_ID and self.AWS_SECRET_ACCESS_KEY and self.S3_BUCKET_NAME):
                    raise ValueError("AWS S3 is configured as STORAGE_BACKEND but S3 credentials are incomplete.")
        return self


    # -- OAuth (Google / GitHub) -----------------------------------------------
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GITHUB_CLIENT_ID: str = ""
    GITHUB_CLIENT_SECRET: str = ""
    # Anthropic (Claude) - primary code-generation model for full-stack builds
    ANTHROPIC_API_KEY: str = ""
    ANTHROPIC_MODEL: str = "claude-sonnet-4-5"


    # -- OpenAI ----------------------------------------------------------------
    OPENAI_API_KEY: str = ""
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_MODEL: str = "gpt-4o"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"

    # -- Gemini ----------------------------------------------------------------
    GEMINI_API_KEY: str = ""
    # Comma/newline-separated Gemini keys, rotated to spread requests and
    # fail over quickly when a key is quota-limited. Keep keys in .env only.
    GEMINI_API_KEYS: str = ""
    AI_GEMINI_TIMEOUT_SECONDS: float = 600.0
    GEMINI_MODEL: str = "gemini-3.1-pro-preview"
    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-2"

    # Separate Gemini models per feature (Higher -> Lower: Pro -> Flash -> Flash-Lite)
    GEMINI_MODEL_AI_CHAT_ASSISTANT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_WEBSITE_CONTENT_GENERATION: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_SEO_GENERATOR: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_SEMANTIC_SEARCH: str = "gemini-embedding-2"
    GEMINI_MODEL_TEMPLATE_RECOMMENDATION: str = "gemini-embedding-2"
    GEMINI_MODEL_ACCESSIBILITY_REVIEW: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_CODE_ASSISTANT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_CODE_DEBUGGING_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_WEBSITE_FRONTEND_GENERATION: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_WEBSITE_BACKEND_GENERATION: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_WEBSITE_DATABASE_GENERATION: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_PLANNING_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_PRODUCTION_PROMPT_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_DESIGNER_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_ARCHITECT_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_TEXT_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_SEO_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_TESTING_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_RELEASE_AUDIT_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_PACKAGING_AGENT: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_TEMPLATE_CODE_EDITOR: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_PROJECT_ZIP_ANALYSIS: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_TRANSLATION: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_BUSINESS_ANALYSIS: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_LOGO_IDEAS: str = "gemini-3.1-pro-preview"
    GEMINI_MODEL_IMAGE_GENERATION: str = "flux"
    GEMINI_MODEL_OCR_DOCUMENT_UNDERSTANDING: str = "gemini-3.1-pro-preview"

    # Alternative models per feature
    ALT_MODEL_AI_CHAT_ASSISTANT: str = "gpt-4o-mini"
    ALT_MODEL_WEBSITE_CONTENT_GENERATION: str = "gpt-4o"
    ALT_MODEL_SEO_GENERATOR: str = "gpt-4o-mini"
    ALT_MODEL_SEMANTIC_SEARCH: str = "text-embedding-3-large"
    ALT_MODEL_TEMPLATE_RECOMMENDATION: str = "text-embedding-3-large"
    ALT_MODEL_ACCESSIBILITY_REVIEW: str = "gpt-4o-mini"
    ALT_MODEL_CODE_ASSISTANT: str = "gpt-4o"
    ALT_MODEL_CODE_DEBUGGING_AGENT: str = "gpt-4o"
    ALT_MODEL_PROJECT_ZIP_ANALYSIS: str = "gpt-4o"
    ALT_MODEL_TRANSLATION: str = "gpt-4o-mini"
    ALT_MODEL_BUSINESS_ANALYSIS: str = "gpt-4o"
    ALT_MODEL_LOGO_IDEAS: str = "gpt-4o-mini"
    ALT_MODEL_IMAGE_GENERATION: str = "dall-e-3"
    ALT_MODEL_OCR_DOCUMENT_UNDERSTANDING: str = "gpt-4o"

    # -- Kimi (Moonshot AI) ----------------------------------------------------
    KIMI_API_KEY: str = ""
    KIMI_BASE_URL: str = "https://api.moonshot.ai/v1"
    KIMI_MODEL: str = "kimi-k2.6"

    # -- Multi-Model Swarm Provider Assignments --------------------------------
    # Primary AI provider across all features & agents:
    # Set to 'kimi', 'gemini', 'groq', 'ollama', 'openrouter', or another supported provider.
    # Studio agent provider order is scoped in studio_service; these defaults
    # continue to control all other AI features.
    AI_FREE_ONLY: bool = False
    AI_PROVIDER_FALLBACKS: bool = True
    AI_LOCAL_FALLBACKS: bool = True
    AI_WEBSITE_PROVIDER_ORDER: str = "gemini,groq,openrouter,cline"
    AI_WEBSITE_CODE_MAX_OUTPUT_TOKENS: int = 24576
    WEBSITE_PAGE_GENERATION_CONCURRENCY: int = 3
    AI_PRIMARY_PROVIDER: str = "gemini"
    AGENT_PLANNING_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_PLANNING_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_PRODUCTION_PROMPT_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_DESIGNER_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_DESIGNER_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_ARCHITECT_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_TEXT_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_FRONTEND_PROVIDER: str = "gemini,groq,openrouter,cline"
    AGENT_BACKEND_PROVIDER: str = "gemini,groq,openrouter,cline"
    AGENT_DATABASE_PROVIDER: str = "gemini,groq,openrouter,cline"
    AGENT_SEO_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_SEO_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_TESTING_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_TESTING_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_RELEASE_AUDIT_AGENT_PROVIDER: str = "gemini,groq,openrouter,cline"
    AGENT_PACKAGING_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_DEPLOYMENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_DEPLOYMENT_AGENT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_CODE_DEBUGGING_AGENT_PROVIDER: str = "gemini,groq,openrouter,cline"
    AGENT_CODE_ASSISTANT_PROVIDER: str = "groq,gemini,openrouter"
    AGENT_WEBSITE_CONTENT_GENERATION_PROVIDER: str = "gemini,groq,openrouter,cline"
    AGENT_TEMPLATE_CODE_EDITOR_PROVIDER: str = "gemini,groq,openrouter,cline"

    # -- Ollama (Local AI Engine - Higher -> Lower Runnable Qwen Chain) ------
    OLLAMA_BASE_URL: str = "http://localhost:11434/v1"
    OLLAMA_MAX_OUTPUT_TOKENS: int = 16384
    OLLAMA_MODEL: str = "qwen2.5-coder:latest"
    OLLAMA_MODEL_FALLBACK: str = "qwen2.5-coder:7b,qwen2.5:latest,qwen2.5:7b"
    OLLAMA_MODEL_PLANNING: str = "qwen2.5-coder:latest"
    OLLAMA_MODEL_PLANNING_FALLBACK: str = "qwen2.5-coder:7b,qwen2.5:latest,qwen2.5:7b"
    OLLAMA_MODEL_DESIGNER: str = "qwen2.5-coder:latest"
    OLLAMA_MODEL_DESIGNER_FALLBACK: str = "qwen2.5-coder:7b,qwen2.5:latest,qwen2.5:7b"
    OLLAMA_MODEL_SEO: str = "qwen2.5-coder:latest"
    OLLAMA_MODEL_SEO_FALLBACK: str = "qwen2.5-coder:7b,qwen2.5:latest,qwen2.5:7b"
    OLLAMA_MODEL_CODE: str = "qwen2.5-coder:latest,qwen2.5-coder:7b"
    OLLAMA_MODEL_CODE_FALLBACK: str = "qwen2.5:latest,qwen2.5:7b"

    # -- OpenRouter (Free and Paid community & flagship models) ----------------
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MODEL: str = "openrouter/free"
    OPENROUTER_FALLBACK_MODELS: str = "nvidia/nemotron-3.5-lightning:free,google/gemma-4-31b-it:free"

    # -- Groq (Ultra-fast inference) -------------------------------------------
    GROQ_API_KEY: str = ""
    GROQ_BASE_URL: str = "https://api.groq.com/openai/v1"
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    GROQ_FAST_MODEL: str = "qwen/qwen3.8-27b"

    # -- Azure OpenAI ----------------------------------------------------------
    AZURE_OPENAI_API_KEY: str = ""
    AZURE_OPENAI_ENDPOINT: str = ""
    AZURE_OPENAI_API_VERSION: str = "2024-02-15-preview"

    # Azure deployment mappings (leave blank by default, will fallback to AZURE_DEPLOYMENT_CHAT if not set)
    AZURE_DEPLOYMENT_CHAT: str = ""
    AZURE_DEPLOYMENT_AI_CHAT_ASSISTANT: str = ""
    AZURE_DEPLOYMENT_WEBSITE_CONTENT_GENERATION: str = ""
    AZURE_DEPLOYMENT_SEO_GENERATOR: str = ""
    AZURE_DEPLOYMENT_SEMANTIC_SEARCH: str = ""
    AZURE_DEPLOYMENT_TEMPLATE_RECOMMENDATION: str = ""
    AZURE_DEPLOYMENT_ACCESSIBILITY_REVIEW: str = ""
    AZURE_DEPLOYMENT_CODE_ASSISTANT: str = ""
    AZURE_DEPLOYMENT_PROJECT_ZIP_ANALYSIS: str = ""
    AZURE_DEPLOYMENT_TRANSLATION: str = ""
    AZURE_DEPLOYMENT_BUSINESS_ANALYSIS: str = ""
    AZURE_DEPLOYMENT_LOGO_IDEAS: str = ""
    AZURE_DEPLOYMENT_IMAGE_GENERATION: str = ""
    AZURE_DEPLOYMENT_OCR_DOCUMENT_UNDERSTANDING: str = ""



    # -- Qdrant ----------------------------------------------------------------
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: str = ""
    QDRANT_COLLECTION: str = "templates"

    # -- Cloudflare R2 / AWS S3 (used when STORAGE_BACKEND in ('r2', 's3')) ----
    R2_ACCOUNT_ID: str = ""
    R2_ACCESS_KEY_ID: str = ""
    R2_SECRET_ACCESS_KEY: str = ""
    R2_BUCKET_NAME: str = "ai-site-studio"
    R2_PUBLIC_URL: str = ""

    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    S3_BUCKET_NAME: str = "ai-site-studio"
    S3_ENDPOINT_URL: str = ""
    S3_PUBLIC_URL: str = ""

    # -- File Storage ----------------------------------------------------------
    STORAGE_BACKEND: str = "postgres"  # "postgres", "r2", or "s3"
    LOCAL_STORAGE_DIR: str = str(BASE_DIR / "uploads")
    STORAGE_BASE_URL: str = "http://localhost:8000/api/v1/files"

    # -- Razorpay --------------------------------------------------------------
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    # -- Stripe ----------------------------------------------------------------
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    STRIPE_CONNECT_WEBHOOK_SECRET: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""
    STRIPE_HOSTING_PRICE_ID: str = "price_1UXKrELCbq2D9IftDIrZXbYc"
    HOSTING_GRACE_PERIOD_DAYS: int = 3
    DEPLOYMENT_HOST_IP: str = ""

    # -- Strict Real Payment Enforcement ---------------------------------------
    # Keep False in real dev/prod so fake/mock/demo payments are never used.
    ALLOW_MOCK_PAYMENTS: bool = False

    @model_validator(mode="after")
    def isolate_payment_modes(self) -> "Settings":
        """Disable only the mismatched gateway. Never rewrite stored credentials."""
        production = self.ENVIRONMENT.lower() in ("production", "prod")
        wrong_mode = "_test_" if production else "_live_"
        if wrong_mode in self.STRIPE_SECRET_KEY or wrong_mode in self.STRIPE_PUBLISHABLE_KEY:
            self.STRIPE_SECRET_KEY = self.STRIPE_PUBLISHABLE_KEY = ""
            self.STRIPE_WEBHOOK_SECRET = self.STRIPE_CONNECT_WEBHOOK_SECRET = ""
        if wrong_mode in self.RAZORPAY_KEY_ID:
            self.RAZORPAY_KEY_ID = self.RAZORPAY_KEY_SECRET = self.RAZORPAY_WEBHOOK_SECRET = ""
        if production:
            self.ALLOW_MOCK_PAYMENTS = False
        return self

    # -- UPI Direct Payment ----------------------------------------------------
    UPI_MERCHANT_VPA: str = ""
    UPI_MERCHANT_NAME: str = "AI Site Studio"

    # -- SMTP & Email Provider Settings -----------------------------------------
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@aisitestudio.com"
    SMTP_USE_TLS: bool = True
    ENABLE_EMAIL_DELIVERY: bool = True
    RESEND_API_KEY: str = ""
    RESEND_FROM: str = "Site Studio <onboarding@resend.dev>"
    BREVO_API_KEY: str = ""
    # Order alert SMS. Credentials stay in server environment; stores only provide destinations.
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_FROM_NUMBER: str = ""

    # -- Deployment Hosting ----------------------------------------------------
    DEPLOYMENT_PROVIDER: str = "local"
    LOCAL_DEPLOYMENT_ENABLED: bool = False

    # -- Dual Oracle Cloud Workload Isolation (Mine vs Users) ------------------
    # "local" for dev / single server; "remote_oracle" when running separate user workload server
    USER_WORKLOAD_MODE: str = "local"
    # Public URL of Oracle Cloud Instance 2 (e.g. "https://sites.aisitestudio.com" or "http://203.0.113.50:8000")
    USER_WORKLOAD_SERVER_URL: str = ""
    # Public IPv4 of Oracle Cloud Instance 2 (used for DNS A-record verification of customer custom domains)
    USER_WORKLOAD_PUBLIC_IP: str = ""
    # Secure pre-shared sync secret for shipping compiled website bundles from Oracle 1 to Oracle 2
    USER_WORKLOAD_SYNC_SECRET: str = "oracle-workload-sync-secret-change-in-production"

    # GoDaddy Domains API v3 Personal Access Token (domains.domain:read,
    # domains.domain:create, domains.dns:update). Never expose to the frontend.
    GODADDY_PAT: str = ""
    GODADDY_API_BASE_URL: str = "https://api.godaddy.com"
    # Set only when the public reverse proxy provisions TLS for customer domains.
    CUSTOM_DOMAIN_TLS_ENABLED: bool = False

    FRONTEND_URL: str = "http://localhost:5173"
    ALLOWED_ORIGINS: str = ""
    # F-18: Dedicated registrable domain for untrusted user-generated preview/tenant HTML
    USER_CONTENT_DOMAIN: Optional[str] = None
    PREVIEW_SANDBOX_HOST: Optional[str] = None

    # -- File Uploads ----------------------------------------------------------
    # In-memory deep-analysis threshold only. Upload endpoints stream larger
    # files to disk/object storage and do not use this as an upload size cap.
    MAX_UPLOAD_SIZE_MB: int = 50
    ALLOWED_IMAGE_TYPES: str = "image/jpeg,image/png,image/webp,image/gif"
    PIXABAY_API_KEY: str = ""
    # Shared npm package cache used by React/Vue/etc. preview builds.
    NPM_CACHE_DIR: str = str(BASE_DIR / ".cache" / "npm")
    # Optional Docker container name used to bridge API requests to private demo networks.
    STUDIO_DEMO_DOCKER_CLIENT_CONTAINER: str = ""
    STUDIO_DEMO_MAX_CONCURRENT: int = 4
    # Optional Docker-managed cache volume for runtimes whose Docker daemon
    # cannot bind-mount the API container's local NPM_CACHE_DIR path.
    STUDIO_NPM_CACHE_VOLUME: str = ""
    # Keep generation from hanging on cold/offline npm installs or stalled containers.
    STUDIO_BUILD_TIMEOUT_SECONDS: int = 240
    GIT_CLONE_TIMEOUT_SECONDS: int = 300

    # -- Computed Properties ---------------------------------------------------
    @property
    def ALLOWED_ORIGINS_LIST(self) -> List[str]:
        origins = set()
        is_local_environment = self.ENVIRONMENT.lower() in ("development", "local", "test")
        if is_local_environment:
            origins.update({
                "http://localhost:8000",
                "http://127.0.0.1:8000",
                "http://localhost:5173",
                "http://127.0.0.1:5173",
            })
        for o in self.ALLOWED_ORIGINS.split(","):
            cleaned = o.strip()
            if not cleaned:
                continue
            if not is_local_environment and cleaned.lower().startswith(("http://localhost", "http://127.0.0.1", "http://[::1]")):
                continue
            origins.add(cleaned)
            origins.add(cleaned.rstrip("/"))
            origins.add(cleaned.rstrip("/") + "/")
        if self.FRONTEND_URL:
            f_clean = self.FRONTEND_URL.strip()
            if f_clean and (is_local_environment or not f_clean.lower().startswith(("http://localhost", "http://127.0.0.1", "http://[::1]"))):
                origins.add(f_clean)
                origins.add(f_clean.rstrip("/"))
                origins.add(f_clean.rstrip("/") + "/")
        return list(origins)

    @property
    def ALLOWED_IMAGE_TYPES_LIST(self) -> List[str]:
        return [t.strip() for t in self.ALLOWED_IMAGE_TYPES.split(",")]

    @property
    def MAX_UPLOAD_SIZE_BYTES(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def RESOLVED_STORAGE_BASE_URL(self) -> str:
        # 1. Check if Render or container provided the public external URL
        render_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
        if render_url:
            return f"{render_url}/api/v1/files"
        # 2. Check STORAGE_BASE_URL setting
        url = (self.STORAGE_BASE_URL or "").strip().rstrip("/")
        if not url or "localhost" in url or "127.0.0.1" in url:
            if str(self.ENVIRONMENT).lower() in ("production", "prod") or os.getenv("RENDER"):
                return "https://ai-site-studio.onrender.com/api/v1/files"
        return url or "http://localhost:8000/api/v1/files"


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()


settings = get_settings()
