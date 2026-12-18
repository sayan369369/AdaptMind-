"""Small HTTP adapters: no mandatory vendor SDK or implicit provider endpoints."""
from __future__ import annotations

import copy
import errno
import math
import random
import socket
import ssl
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from .diagnostics import provider_error


class LLMError(RuntimeError):
    """Safe error text: never include provider bodies, prompts, keys or URLs."""

    def __init__(self, message: str, *, http_status: int | None = None, upstream=None):
        super().__init__(message)
        self.http_status = http_status
        self.upstream = upstream
        self.agent = None


class CompatibilityError(LLMError):
    pass


class OutputValidationError(LLMError):
    pass


class TruncatedOutputError(OutputValidationError):
    def __init__(self):
        super().__init__("Provider stopped at a token limit. Check maximum output tokens and model context limits.")


def failure_category(exc):
    """Only return fixed categories for public status and metadata logs."""
    if isinstance(exc, LLMError) and exc.http_status is not None:
        return f"http_{exc.http_status}"
    if isinstance(exc, TruncatedOutputError):
        return "truncated_output"
    if isinstance(exc, OutputValidationError):
        return "invalid_output"
    if isinstance(exc, CompatibilityError):
        return "incompatible_request"
    if isinstance(exc, LLMError):
        return "provider_error"
    return "processing_error"


def _transport_failure(exc):
    """Classify wrapped socket errors without exposing URLs, headers or raw messages."""
    cause = exc
    while cause is not None:
        if isinstance(cause, ssl.SSLCertVerificationError):
            return "Provider TLS certificate verification failed. Check the endpoint and trusted certificates.", False
        if isinstance(cause, socket.gaierror):
            return "Could not resolve the provider hostname. Check the base URL and DNS.", cause.errno == socket.EAI_AGAIN
        if isinstance(cause, OSError) and (
            cause.errno in (errno.EACCES, errno.EPERM, 10013) or getattr(cause, "winerror", None) == 10013
        ):
            return ("Outbound access to the provider was blocked. Run the backend from a terminal "
                    "with network access and check firewall permissions."), False
        cause = cause.__cause__ or cause.__context__
    if isinstance(exc, httpx.TimeoutException):
        return "Provider request timed out. Check availability and the configured timeout.", True
    return "Provider connection failed. Check the API base URL and backend network access.", True


def _retry_delay(response):
    """Accept relative seconds, HTTP dates and unambiguous Unix reset timestamps."""
    retry = response.headers.get("retry-after", "").strip()
    if retry:
        try:
            delay = float(retry)
            if math.isfinite(delay) and 0 <= delay <= 31_536_000:
                return delay
        except ValueError:
            try:
                delay = (parsedate_to_datetime(retry) - datetime.now(timezone.utc)).total_seconds()
                if delay > 0:
                    return delay
            except (ValueError, TypeError, OverflowError):
                pass
    if response.status_code == 429:
        reset = response.headers.get("x-ratelimit-reset", "").strip()
        if len(reset) in (10, 13) and reset.isascii() and reset.isdigit():
            delay = int(reset) / (1000 if len(reset) == 13 else 1) - time.time()
            if 0 < delay <= 31_536_000:
                return delay
    return None


def request(config, method, path, **kwargs):
    headers = {"Content-Type": "application/json"}
    if config.provider == "anthropic":
        headers.update({"x-api-key": config.api_key.get_secret_value(), "anthropic-version": config.api_version})
    else:
        headers["Authorization"] = "Bearer " + config.api_key.get_secret_value()
    for attempt in range(config.max_retries + 1):
        try:
            with httpx.Client(timeout=config.timeout, follow_redirects=False, trust_env=False) as client:
                response = client.request(method, config.base_url + path, headers=headers, **kwargs)
        except (httpx.InvalidURL, UnicodeError, httpx.LocalProtocolError):
            raise CompatibilityError("Check API endpoint, key and header formatting") from None
        except httpx.TransportError as exc:
            message, retryable = _transport_failure(exc)
            if not retryable or attempt == config.max_retries:
                raise LLMError(message) from None
            time.sleep(min(2 ** attempt + random.random(), 10))
            continue
        if response.status_code == 429 or response.status_code in (500, 502, 503, 504, 529):
            delay = _retry_delay(response)
            if attempt == config.max_retries or (delay is not None and delay > 60):
                if response.status_code == 429:
                    message = "Provider rate limit reached (HTTP 429)."
                    if delay and delay > 0:
                        message += f" Wait at least {math.ceil(delay)} seconds before retrying."
                    else:
                        message += " No reset time was supplied. Wait before retrying and check your provider quota."
                else:
                    message = f"Provider unavailable (HTTP {response.status_code}). Retry later."
                raise LLMError(message, http_status=response.status_code, upstream=provider_error(response))
            time.sleep(delay if delay is not None else 2 ** attempt + random.random())
            continue
        if response.status_code == 413:
            raise CompatibilityError(
                "The provider rejected the request size (HTTP 413). Check the input size, maximum "
                "output tokens and account token limits. No content was truncated.", http_status=413, upstream=provider_error(response))
        if response.status_code == 404:
            upstream = provider_error(response)
            if path == "/models":
                hint = "Model discovery is unavailable at this API base URL. Verify the version path."
            elif upstream.get("code") in ("model_not_found", "invalid_model") or upstream.get("reason") in ("model_or_access", "invalid_model"):
                hint = "The provider cannot find the model or grant access to it. Check the effective model ID and its source against this provider's catalog."
            elif upstream.get("reason") == "no_matching_endpoint":
                hint = "No matching provider endpoint is available. Check model access and routing constraints."
            else:
                hint = "Check the API root, version path, model ID and model access."
            raise CompatibilityError(f"HTTP 404. {hint} No fallback was used.", http_status=404, upstream=upstream)
        if response.status_code in (400, 405, 422):
            raise CompatibilityError(f"Provider rejected model, endpoint, schema or parameters (HTTP {response.status_code}). Check selected protocol and structured-output mode; no fallback was used.",
                                     http_status=response.status_code, upstream=provider_error(response))
        if response.status_code >= 300:
            raise LLMError(f"Provider request rejected (HTTP {response.status_code}); check credentials and access",
                           http_status=response.status_code, upstream=provider_error(response))
        try:
            return response.json()
        except ValueError:
            raise OutputValidationError("Provider returned a non-JSON response") from None


def _usage(usage, input_key, output_key):
    def count(key):
        value = usage.get(key) if isinstance(usage, dict) else None
        return value if type(value) is int and value >= 0 else None
    return {"input_tokens": count(input_key), "output_tokens": count(output_key)}


def strict_schema(schema):
    schema = copy.deepcopy(schema)
    def visit(node):
        if isinstance(node, dict):
            node.pop("default", None)
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"])
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)
    visit(schema)
    return schema


class OpenAICompatibleAdapter:
    operation = "/chat/completions"

    def complete(self, config, messages, schema=None):
        payload = {"model": config.model, "messages": messages}
        if config.temperature is not None:
            payload["temperature"] = config.temperature
        if config.max_tokens is not None:
            payload[config.token_parameter] = config.max_tokens
        if schema and config.structured_output == "json_schema":
            payload["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "agent_output", "strict": True, "schema": strict_schema(schema)}}
        elif schema and config.structured_output == "json_object":
            payload["response_format"] = {"type": "json_object"}
        data = request(config, "POST", self.operation, json=payload)
        try:
            choice = data["choices"][0]
            if choice.get("finish_reason") == "length":
                raise TruncatedOutputError()
            if choice.get("finish_reason") != "stop":
                raise OutputValidationError("Model did not finish normally (truncation, refusal or unsupported tool call)")
            if choice["message"].get("refusal"):
                raise OutputValidationError("Model refused the request")
            content = choice["message"]["content"]
            if not isinstance(content, str) or not content.strip():
                raise OutputValidationError("Model returned empty or unsupported content")
            usage = data.get("usage") or {}
            return content, _usage(usage, "prompt_tokens", "completion_tokens")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise OutputValidationError("Malformed chat completion response") from None

    def models(self, config):
        data = request(config, "GET", "/models")
        try:
            return sorted({item["id"] for item in data["data"] if isinstance(item.get("id"), str)})
        except (TypeError, KeyError, AttributeError):
            raise CompatibilityError("Provider does not expose a compatible model list") from None


class AnthropicAdapter:
    operation = "/messages"

    def complete(self, config, messages, schema=None):
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        turns = [m for m in messages if m["role"] != "system"] or [{"role": "user", "content": "Follow the system instructions."}]
        payload = {"model": config.model, "system": system, "messages": turns, "max_tokens": config.max_tokens}
        if config.temperature is not None:
            payload["temperature"] = config.temperature
        if schema and config.structured_output == "tools":
            payload["tools"] = [{"name": "agent_output", "description": "Return validated agent output", "input_schema": schema}]
            payload["tool_choice"] = {"type": "tool", "name": "agent_output"}
        data = request(config, "POST", self.operation, json=payload)
        try:
            import json
            if data.get("stop_reason") in ("max_tokens", "model_context_window_exceeded"):
                raise TruncatedOutputError()
            if schema and config.structured_output == "tools":
                blocks = [b for b in data["content"] if b["type"] == "tool_use" and b.get("name") == "agent_output"]
                if data.get("stop_reason") != "tool_use" or len(blocks) != 1:
                    raise OutputValidationError("Model did not return the required structured tool result")
                content = json.dumps(blocks[0]["input"])
            else:
                if data.get("stop_reason") != "end_turn":
                    raise OutputValidationError("Model did not finish normally")
                content = "".join(b["text"] for b in data["content"] if b["type"] == "text")
            if not content.strip():
                raise OutputValidationError("Model returned empty content")
            usage = data.get("usage") or {}
            return content, _usage(usage, "input_tokens", "output_tokens")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise OutputValidationError("Malformed messages response") from None

    def models(self, config):
        ids, after = set(), ""
        for _ in range(100):
            data = request(config, "GET", "/models", params={"after_id": after} if after else {})
            try:
                ids.update(item["id"] for item in data["data"])
                if not data.get("has_more"):
                    return sorted(ids)
                cursor = data["last_id"]
                if cursor == after:
                    break
                after = cursor
            except (KeyError, TypeError):
                break
        raise CompatibilityError("Provider returned an invalid or incomplete model list")


ADAPTERS = {"openai_compatible": OpenAICompatibleAdapter(), "anthropic": AnthropicAdapter()}
