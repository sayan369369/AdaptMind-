from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections import deque

from langchain_core.messages import AIMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, ValidationError

from .adapters import ADAPTERS, LLMError, OutputValidationError, failure_category
from .config import AGENTS, ConfigurationError, config_store, mock_enabled
from .diagnostics import target

logger = logging.getLogger("interview.inference")
_events = deque(maxlen=1000)
_lock = threading.Lock()


def execution_events():
    with _lock:
        return list(_events)


def _record(agent, config, operation, started, offline, error, usage):
    event = {"agent": agent if agent in AGENTS else "unknown", **target(config, operation),
             "mock": offline, "status": "error" if error else "ok",
             "duration_ms": round((time.monotonic() - started) * 1000), **usage}
    if error:
        event["error_category"] = failure_category(error)
        if isinstance(error, (LLMError, ConfigurationError)):
            error.agent = event["agent"]
        if isinstance(error, LLMError):
            event["http_status"] = error.http_status
            if error.upstream:
                event["provider_error"] = error.upstream
    with _lock:
        _events.append(event)
    logger.log(logging.WARNING if error else logging.INFO, "inference %s", json.dumps(event))
    return event


def discover_models(agent, config):
    started = time.monotonic()
    try:
        return ADAPTERS[config.provider].models(config)
    except Exception as exc:
        _record(agent, config, "/models", started, False, exc, {})
        raise


def _mock(agent, messages, schema):
    """Synthetic protocol fixtures only; never a clinical model or accuracy benchmark."""
    text = "\n".join(m["content"] for m in messages)
    if schema:
        name = schema.__name__
        if name == "RedFlagResponse":
            answer = messages[-1]["content"].lower()
            risk = any(s in answer for s in ("kill myself", "want to die", "self-harm", "suicide", "hurt myself"))
            return json.dumps({"answer": "YES" if risk else "NO", "explanation": "Synthetic safety fixture; clinician review required for real use."})
        if name == "ClassificationResult":
            match = re.search(r"Question Type:\s*(\w+)", text)
            response_type = match.group(1) if match else "yes_no"
            answer = text.rsplit("Patient Response:", 1)[-1]
            if "MOCK_UNCLEAR" in answer:
                label = "need more clarification"
            elif "MOCK_EXPLAIN" in answer:
                label = "explain request"
            elif response_type == "quantity":
                label = "valid_quantity"
            elif response_type in ("text", "descriptive"):
                label = "valid_response"
            else:
                label = "no"
            return json.dumps({"classification": label, "reasoning": "Synthetic evaluator fixture.", "extracted_quantity": None})
        if name == "CriteriaGroupResult":
            return json.dumps({"diagnosis": False, "reasoning": "Synthetic fixture, not a clinical assessment.", "timeFrame": None})
        if name == "MDEProfile":
            return json.dumps({"id": 0, "Tier of Symptom Disclosure": "Tier 1: Superficial/Vague",
                               "Emotion/Tone Tier": "Neutral/Cooperative", "System Prompt": "Synthetic offline profile."})
        if name == "ConversationClassification":
            return json.dumps({"is_depression_related": False, "confidence": 0.0, "key_indicators": []})
        if name == "DiagnosisOutput":
            return json.dumps({key: {"diagnosis": False, "reasoning": "Synthetic fixture."}
                               for key in schema.model_fields})
        if name == "DiagnosisResult":
            return json.dumps({"classification": "No", "reasoning": "Synthetic fixture.", "red_flags": "Not assessed clinically"})
        if name == "BmiResult":
            return json.dumps({"below_normal": False, "reasoning": "Synthetic BMI fixture."})
        if name == "ConnectivityResult":
            return '{"ok": true}'
        raise OutputValidationError(f"No offline fixture registered for schema {name}")
    if agent == "patient":
        return "No. This is a synthetic patient response."
    if agent == "questioner":
        match = re.search(r"Current question to present:\s*(.*?)\n\s*Instructions:", text, re.S)
        return match.group(1).strip() if match else "Could you clarify your answer to the current question?"
    return "Synthetic offline response."


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise OutputValidationError("Duplicate keys in structured model output")
        result[key] = value
    return result


class AgentLLM(Runnable):
    def __init__(self, agent, schema=None, config=None):
        self.agent, self.schema, self.config = agent, schema, config

    def with_structured_output(self, schema):
        if not isinstance(schema, type) or not issubclass(schema, BaseModel):
            raise TypeError("Structured output requires a Pydantic model")
        return AgentLLM(self.agent, schema, self.config)

    def invoke(self, messages, config=None, **kwargs):
        config = self.config or config_store.resolve(self.agent)
        offline = mock_enabled()
        started = time.monotonic()
        usage = {}
        failure = None
        try:
            if hasattr(messages, "to_messages"):
                messages = messages.to_messages()
            if isinstance(messages, str):
                messages = [{"role": "user", "content": messages}]
            normalized = []
            for message in messages:
                if isinstance(message, dict):
                    role, content = message["role"], message["content"]
                else:
                    role = {"human": "user", "ai": "assistant", "system": "system"}.get(message.type)
                    content = message.content
                if role not in ("user", "assistant", "system") or not isinstance(content, str):
                    raise LLMError("Only text chat messages are supported")
                # All outgoing text, including history, uses the existing privacy filter.
                from backend.agent_core.utils.redact_sensitive import sanitize_for_llm
                normalized.append({"role": role, "content": content if offline else sanitize_for_llm(content)})
            if offline:
                raw = _mock(self.agent, normalized, self.schema)
                usage = {"input_tokens": 0, "output_tokens": 0}
            else:
                config.require_live()
                schema = self.schema.model_json_schema() if self.schema else None
                if schema:
                    normalized = [{"role": "system", "content": "Return only a JSON object matching this schema. Use brief evidence summaries, not private chain-of-thought.\n" + json.dumps(schema)}] + normalized
                raw, usage = ADAPTERS[config.provider].complete(config, normalized, schema)
            if self.schema:
                try:
                    parsed = json.loads(raw, object_pairs_hook=_unique_object)
                    result = self.schema.model_validate(parsed, strict=True)
                except (json.JSONDecodeError, ValidationError):
                    raise OutputValidationError("Model output failed required schema validation; no fallback was used") from None
            else:
                result = AIMessage(content=raw, response_metadata={"model": config.model, "provider": config.provider, "mock": offline, "usage": usage})
            return result
        except Exception as exc:
            failure = exc
            raise
        finally:
            _record(self.agent, config, ADAPTERS[config.provider].operation, started, offline, failure, usage)


def get_llm(agent="questioner"):
    # Resolve per invocation: edits take effect without process restart or stale key caches.
    return AgentLLM(agent)
