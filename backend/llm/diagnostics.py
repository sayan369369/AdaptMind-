"""Safe provider metadata. Never log response bodies, arbitrary error strings or request content."""
import os
import re
from urllib.parse import urlsplit


def provider_error(response):
    # Providers can echo prompts and keys in any free-text field, including error.code.
    # Keep only known identifiers and recognizable, fixed message fragments.
    try:
        error = response.json()
    except (ValueError, UnicodeError):
        return {"reason": "non_json_error"}
    if isinstance(error, dict):
        error = error.get("error", error)
    if not isinstance(error, dict):
        return {"reason": "unclassified_error"}
    allowed = {
        "model_not_found", "model_decommissioned", "invalid_request_error",
        "not_found_error", "invalid_api_key", "authentication_error", "permission_error",
        "rate_limit_exceeded", "rate_limit_error", "insufficient_quota", "invalid_model",
        "invalid_json_schema", "unsupported_parameter", "json_validate_failed",
        "context_length_exceeded", "invalid_parameter", "unknown_url", "server_error",
    }
    safe = {field: value for field in ("code", "type", "param")
            if isinstance(value := error.get(field), str) and value in allowed}
    if type(error.get("code")) is int and error["code"] == response.status_code:
        safe["code"] = response.status_code
    if error.get("param") in ("model", "max_tokens", "max_completion_tokens", "response_format", "temperature"):
        safe["param"] = error["param"]
    message = str(error.get("message", "")).lower()
    for fragment, reason in (
        ("no endpoints found", "no_matching_endpoint"),
        ("no endpoints available", "no_matching_endpoint"),
        ("unknown request url", "unknown_url"),
        ("does not exist", "model_or_access" if "model" in message else "not_found"),
        ("model not found", "model_or_access"),
        ("not a valid model", "invalid_model"),
        ("decommissioned", "model_decommissioned"),
        ("rate limit", "rate_limited"),
        ("response_format", "response_format"),
        ("max_completion_tokens", "max_completion_tokens"),
        ("max_tokens", "max_tokens"),
    ):
        if fragment in message:
            safe["reason"] = reason
            break
    return safe or {"reason": "unclassified_error"}


def target(config, operation):
    url = urlsplit(config.base_url)
    host = url.hostname or ""
    # Only show standard API root components. Proxies may embed credentials in paths.
    root = url.path if re.fullmatch(r"(?:/(?:api|openai|v[0-9]+(?:beta)?))*", url.path) else "/[redacted]"
    model = config.model
    secrets = [config.api_key.get_secret_value(), os.getenv("APP_PASSWORD"), os.getenv("CONFIG_ENCRYPTION_KEY")]
    if any(secret and secret in host for secret in secrets):
        host = "[redacted]"
    if (not re.fullmatch(r"[a-zA-Z0-9_.~:/@+-]{1,160}", model) or
            any(secret and secret in model for secret in secrets) or
            re.search(r"(?:^|/)(?:sk-|gsk_|AIza)", model)):
        model = "[redacted]"
    authority = host + (f":{url.port}" if url.port else "")
    return {"provider": config.provider, "host": host, "model": model,
            "endpoint": f"https://{authority}{root}{operation}" if host else ""}
