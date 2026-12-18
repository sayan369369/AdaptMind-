from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Literal
from urllib.parse import unquote, urlsplit

from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
AGENTS = ("default", "questioner", "evaluator", "navigator", "diagnoser", "patient", "safety")


class ConfigurationError(ValueError):
    agent: str | None = None


class ModelConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Literal["openai_compatible", "anthropic"] = "openai_compatible"
    api_key: SecretStr = SecretStr("")
    base_url: str = ""
    model: str = ""
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1, le=1000000)
    timeout: float = Field(default=60, gt=0, le=600)
    max_retries: int = Field(default=2, ge=0, le=5)
    structured_output: Literal["json_schema", "json_object", "prompt_json", "tools"] = "prompt_json"
    token_parameter: Literal["max_tokens", "max_completion_tokens"] = "max_tokens"
    api_version: str = "2023-06-01"

    @field_validator("provider", mode="before")
    @classmethod
    def normalize_provider(cls, value):
        if not isinstance(value, str):
            return value
        name = value.strip().lower()
        if name in {"openai", "openai-compatible"}:
            return "openai_compatible"
        return name

    @field_validator("model", "base_url", "api_version", mode="before")
    @classmethod
    def trim_value(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("base_url")
    @classmethod
    def validate_url(cls, value):
        if not value:
            return value
        if any(ord(c) <= 32 for c in value) or "\\" in value:
            raise ValueError("Invalid endpoint")
        parsed = urlsplit(value)
        _ = parsed.port  # Reject malformed ports before dispatch.
        if parsed.scheme != "https" or not parsed.hostname or parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
            raise ValueError("Base URL must be HTTPS without credentials, query or fragment")
        path = unquote(parsed.path).rstrip("/").lower()
        if path.endswith(("/chat/completions", "/messages", "/models", "/responses")):
            raise ValueError("Supply the API base URL without the operation path")
        return value.rstrip("/")

    def require_live(self):
        if not self.base_url or not self.model or not self.api_key.get_secret_value():
            raise ConfigurationError("Configure API key, base URL and model ID for this agent or Shared defaults")
        if self.provider == "anthropic":
            if self.max_tokens is None:
                raise ConfigurationError("Anthropic requires maximum tokens")
            if self.structured_output not in ("tools", "prompt_json"):
                raise ConfigurationError("Anthropic adapter supports tools or prompt_json structured output")
        elif self.structured_output == "tools":
            raise ConfigurationError("OpenAI-compatible adapter supports json_schema, json_object or prompt_json")


class ConfigStore:
    """Encrypted server-side settings; reads never return secrets to the browser."""
    def __init__(self, path=None):
        self.path = Path(path or os.getenv("LLM_CONFIG_PATH") or ROOT / ".private" / "models.enc")
        self.lock = threading.RLock()

    def _cipher(self):
        key = os.getenv("CONFIG_ENCRYPTION_KEY", "")
        if not key:
            raise ConfigurationError("Set CONFIG_ENCRYPTION_KEY before saving model configuration")
        try:
            return Fernet(key.encode())
        except ValueError:
            raise ConfigurationError("CONFIG_ENCRYPTION_KEY must be a Fernet key") from None

    def read(self):
        with self.lock:
            if not self.path.exists():
                return {}
            try:
                return json.loads(self._cipher().decrypt(self.path.read_bytes()))
            except (InvalidToken, ValueError):
                raise ConfigurationError("Cannot decrypt model configuration; check encryption key") from None

    def save(self, agent, patch):
        if agent not in AGENTS:
            raise ConfigurationError("Unknown agent")
        with self.lock:
            data = self.read()
            current = data.get(agent, {})
            for key, value in patch.items():
                if key not in ModelConfig.model_fields:
                    raise ConfigurationError("Unknown configuration field")
                if isinstance(value, str):
                    value = value.strip()
                if key == "api_key" and value == "":
                    continue  # Empty password input preserves the stored key; null clears override.
                if value is None or value == "":
                    current.pop(key, None)
                else:
                    current[key] = value
            resolved = self.resolve(agent, {**data, agent: current})
            if "provider" in current:
                current["provider"] = resolved.provider
            data[agent] = current
            ciphertext = self._cipher().encrypt(json.dumps(data).encode())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            with open(temporary, "wb") as handle:
                os.chmod(temporary, 0o600)
                handle.write(ciphertext)
            temporary.replace(self.path)

    def _fields(self, agent, data):
        if agent not in AGENTS:
            raise ConfigurationError("Unknown agent")
        values = {}
        sources = {field: "built-in" for field in ModelConfig.model_fields}
        for scope in dict.fromkeys(("default", agent)):
            for field in ModelConfig.model_fields:
                variable = f"{scope.upper()}_{field.upper()}"
                value = os.getenv(variable, "")
                if value.strip():
                    values[field] = value.strip()
                    sources[field] = variable
            for field, value in data.get(scope, {}).items():
                values[field] = value
                sources[field] = "saved shared default" if scope == "default" else "saved agent override"
        return values, sources

    def resolve(self, agent, data=None):
        values, _ = self._fields(agent, self.read() if data is None else data)
        try:
            return ModelConfig(**values)
        except ValidationError as exc:
            # Report field names only. Validation inputs can contain credentials.
            fields = {str(e["loc"][0]) for e in exc.errors(include_input=False)}
            names = ", ".join(f"{agent.upper()}_{field.upper()}" for field in sorted(fields))
            hint = ("Use openai_compatible, openai or anthropic for the provider."
                    if "provider" in fields else "Check the HTTPS URL and parameter ranges.")
            if "base_url" in fields:
                hint = "Use an HTTPS API root with its version path. Omit credentials, query strings and operation paths such as /chat/completions or /models."
            error = ConfigurationError(f"Invalid model configuration for {names}. {hint}")
            error.agent = agent
            raise error from None

    def public(self):
        data = self.read()
        result = {}
        for agent in AGENTS:
            resolved = self.resolve(agent, data)
            effective = resolved.model_dump(exclude={"api_key"})
            overrides = {k: v for k, v in data.get(agent, {}).items() if k != "api_key"}
            _, sources = self._fields(agent, data)
            result[agent] = {"effective": effective, "overrides": overrides, "sources": sources,
                             "has_api_key": bool(resolved.api_key.get_secret_value())}
        return {"agents": result, "mock": mock_enabled()}


def mock_enabled():
    return os.getenv("MOCK_LLM", "true").strip().lower() != "false"


config_store = ConfigStore()
