"""Load every setting from the repository's .env once, and fail early on anything invalid."""

from functools import cache
from pathlib import Path
from typing import Literal

from auth import KeycloakConfig
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Found from this file, not the working directory: backend/src/scope/settings.py -> root.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENVIRONMENT_FILE = ".env"

__all__ = ["ConfigurationError", "Settings", "get_settings", "load_settings"]


class ConfigurationError(Exception):
    """Raised when a setting is missing from .env or invalid."""


class Section(BaseModel):
    """Base for settings sections: immutable, and unknown fields are rejected."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class VectorStoreSettings(Section):
    """Where the Chroma store lives and which collection holds the passages."""

    path: Path
    collection_name: str = Field(min_length=3)


class EmbeddingSettings(Section):
    """The Ollama embedding model shared by indexing and search."""

    host: str
    name: str
    timeout_seconds: float = Field(gt=0)


class GenerationSettings(Section):
    """The model that writes answers; host applies to Ollama only."""

    provider: Literal["anthropic", "ollama"]
    name: str
    max_tokens: int = Field(gt=0)
    host: str | None = None


class RetrievalSettings(Section):
    """How many passages are given to the answer model."""

    passages_sent_to_model: int = Field(gt=0)


class IndexingSettings(Section):
    """Where documents live and how they are split into passages, in characters."""

    documents_path: Path
    chunk_size: int = Field(gt=0)
    chunk_overlap: int = Field(ge=0)

    @model_validator(mode="after")
    def overlap_fits(self) -> IndexingSettings:
        """Require the overlap to be smaller than a passage.

        Raises:
            ValueError: chunk_overlap is not smaller than chunk_size.
        """
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        return self


class AdminSettings(Section):
    """Where uploads and their tags are kept, and the largest upload accepted."""

    uploads_folder: str = Field(pattern=r"^[a-z0-9-]+$")
    manifest: str
    max_upload_megabytes: int = Field(gt=0)


class KeycloakSettings(Section):
    """The realm, the client users sign in to, and the service-account client."""

    url: str
    realm: str
    client_id: str
    entitlements_client_id: str


class EntitlementSettings(Section):
    """How long a scope token lives and how many users' tokens are cached."""

    token_lifetime_seconds: int = Field(gt=0)
    cache_max_users: int = Field(gt=0)


class AuditSettings(Section):
    """The decision log file."""

    path: Path


class Secrets(BaseSettings):
    """Secrets read from .env; each is None when not set."""

    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    anthropic_api_key: SecretStr | None = None
    entitlements_client_secret: SecretStr | None = None


class Environment(BaseSettings):
    """The .env keys this application reads, one field each. None has a default."""

    model_config = SettingsConfigDict(extra="ignore", frozen=True)

    log_level: str
    keycloak_url: str
    keycloak_realm: str
    keycloak_client_id: str
    entitlements_client_id: str
    chroma_path: str
    chroma_collection: str
    ollama_url: str
    embedding_model: str
    embedding_timeout_seconds: str
    answer_provider: str
    answer_model: str
    max_tokens: str
    passages_sent: str
    chunk_size: str
    chunk_overlap: str
    documents_path: str
    uploads_folder: str
    manifest: str
    max_upload_megabytes: str
    scope_token_lifetime_seconds: str
    scope_token_cache_max_users: str
    audit_path: str


class Settings(Section):
    """Every application setting, grouped by concern, with paths resolved against the root."""

    project_root: Path
    log_level: Literal["debug", "info", "warning", "error"]
    keycloak: KeycloakSettings
    entitlements: EntitlementSettings
    audit: AuditSettings
    vector_store: VectorStoreSettings
    embedding_model: EmbeddingSettings
    generation_model: GenerationSettings
    retrieval: RetrievalSettings
    indexing: IndexingSettings
    admin: AdminSettings
    secrets: Secrets

    @property
    def uploads_path(self) -> Path:
        """The folder ingested files are copied to."""
        return self.indexing.documents_path / self.admin.uploads_folder

    @property
    def admin_manifest_path(self) -> Path:
        """The manifest file holding every ingested file's tags."""
        return self.resolve_path(self.admin.manifest)

    def keycloak_config(self) -> KeycloakConfig:
        """The realm settings with the service-account secret, as the layer takes them.

        Raises:
            ConfigurationError: ENTITLEMENTS_CLIENT_SECRET is not set.
        """
        secret = self.secrets.entitlements_client_secret
        if secret is None:
            raise ConfigurationError("ENTITLEMENTS_CLIENT_SECRET is not set")
        return KeycloakConfig(**self.keycloak.model_dump(), entitlements_client_secret=secret)

    def resolve_path(self, value: str) -> Path:
        """Resolve a configured path.

        Args:
            value: A path from the settings.

        Returns:
            The path itself if absolute, otherwise the path under the project root.
        """
        path = Path(value).expanduser()
        return path if path.is_absolute() else (self.project_root / path).resolve()


def load_settings(project_root: Path | None = None) -> Settings:
    """Load and validate every setting from a .env file.

    Args:
        project_root: The folder holding .env; the repository root when omitted.

    Returns:
        The validated settings.

    Raises:
        ConfigurationError: .env is missing, a key is missing, or a value is invalid.
    """
    root = (project_root or PROJECT_ROOT).resolve()
    environment_file = root / ENVIRONMENT_FILE
    if not environment_file.is_file():
        raise ConfigurationError(f"{environment_file} not found; copy .env.example and fill it in")
    try:
        env = Environment(_env_file=environment_file, _env_file_encoding="utf-8")
        return Settings(
            project_root=root,
            log_level=env.log_level,
            keycloak=KeycloakSettings(
                url=env.keycloak_url,
                realm=env.keycloak_realm,
                client_id=env.keycloak_client_id,
                entitlements_client_id=env.entitlements_client_id,
            ),
            entitlements=EntitlementSettings(
                token_lifetime_seconds=env.scope_token_lifetime_seconds,
                cache_max_users=env.scope_token_cache_max_users,
            ),
            audit=AuditSettings(path=root / env.audit_path),
            vector_store=VectorStoreSettings(
                path=root / env.chroma_path, collection_name=env.chroma_collection
            ),
            embedding_model=EmbeddingSettings(
                host=env.ollama_url,
                name=env.embedding_model,
                timeout_seconds=env.embedding_timeout_seconds,
            ),
            generation_model=GenerationSettings(
                provider=env.answer_provider, name=env.answer_model, max_tokens=env.max_tokens
            ),
            retrieval=RetrievalSettings(passages_sent_to_model=env.passages_sent),
            indexing=IndexingSettings(
                documents_path=root / env.documents_path,
                chunk_size=env.chunk_size,
                chunk_overlap=env.chunk_overlap,
            ),
            admin=AdminSettings(
                uploads_folder=env.uploads_folder,
                manifest=env.manifest,
                max_upload_megabytes=env.max_upload_megabytes,
            ),
            secrets=Secrets(_env_file=environment_file, _env_file_encoding="utf-8"),
        )
    except ValidationError as error:
        raise ConfigurationError(f"{environment_file} is not usable: {error}") from error


@cache
def get_settings() -> Settings:
    """The repository's settings, loaded once per process."""
    return load_settings()
