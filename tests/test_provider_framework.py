import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import HumanMessage

from backend.llm.config import ConfigStore, ModelConfig, ConfigurationError, config_store
from backend.llm.factory import get_llm, AgentLLM, execution_events
from backend.llm.adapters import LLMError, CompatibilityError, OutputValidationError
from backend.agent_core.interview_agent.models import InterviewState, ModuleLoader, ClassificationResult
from backend.agent_core.interview_agent import nodes


def test_inheritance_and_encryption(monkeypatch):
    monkeypatch.setenv("DEFAULT_API_KEY", "synthetic-shared-key")
    monkeypatch.setenv("DEFAULT_MODEL", "synthetic-model-a")
    monkeypatch.setenv("QUESTIONER_MODEL", "")
    monkeypatch.setenv("DEFAULT_TEMPERATURE", "0.4")
    assert config_store.resolve("questioner").model == "synthetic-model-a"
    config_store.save("questioner", {"model": "synthetic-model-b", "api_key": "synthetic-private-key", "temperature": 0})
    assert config_store.resolve("questioner").temperature == 0
    assert config_store.resolve("patient").model == "synthetic-model-a"
    assert b"synthetic-private-key" not in config_store.path.read_bytes()
    assert "synthetic-private-key" not in json.dumps(config_store.public())
    assert ConfigStore(config_store.path).resolve("questioner").model == "synthetic-model-b"
    config_store.save("questioner", {"api_key": ""})
    assert config_store.resolve("questioner").api_key.get_secret_value() == "synthetic-private-key"
    config_store.save("questioner", {"api_key": None, "model": ""})
    assert config_store.resolve("questioner").api_key.get_secret_value() == "synthetic-shared-key"
    assert config_store.resolve("questioner").model == "synthetic-model-a"


def test_provider_aliases_on_settings_page(client, monkeypatch):
    monkeypatch.setenv("DEFAULT_PROVIDER", "openai")
    monkeypatch.setenv("SAFETY_PROVIDER", "OpenAI")
    monkeypatch.setenv("DEFAULT_MODEL", "synthetic-choice")
    monkeypatch.setenv("DEFAULT_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("DEFAULT_API_KEY", "synthetic-key")
    response = client.get("/model-config")
    assert response.status_code == 200 and "synthetic-key" not in response.text
    for agent in response.json()["agents"].values():
        assert agent["effective"]["provider"] == "openai_compatible"
        assert agent["effective"]["model"] == "synthetic-choice"
        assert agent["effective"]["base_url"] == "https://example.invalid/v1"
    config_store.save("patient", {"provider": "openai-compatible"})
    assert config_store.public()["agents"]["patient"]["overrides"]["provider"] == "openai_compatible"


def test_saved_model_from_previous_catalog_and_explicit_clear(client, monkeypatch, caplog):
    monkeypatch.setenv("DEFAULT_BASE_URL", "https://provider.invalid/openai/v1/")
    monkeypatch.setenv("DEFAULT_MODEL", "shared-choice")
    monkeypatch.setenv("DEFAULT_API_KEY", "synthetic-key")
    monkeypatch.setenv("DEFAULT_TOKEN_PARAMETER", "max_completion_tokens")
    monkeypatch.setenv("QUESTIONER_MODEL", "")
    monkeypatch.setenv("QUESTIONER_MAX_TOKENS", "100")
    config_store.save("questioner", {"model": "old-catalog-choice"})
    settings = client.get("/model-config").json()["agents"]["questioner"]
    assert settings["sources"]["model"] == "saved agent override"
    assert settings["sources"]["api_key"] == "DEFAULT_API_KEY"
    calls = []

    def handler(request):
        assert str(request.url) == "https://provider.invalid/openai/v1/chat/completions"
        payload = json.loads(request.content)
        assert payload["max_completion_tokens"] == 100 and "max_tokens" not in payload
        calls.append(payload["model"])
        if payload["model"] == "old-catalog-choice":
            return httpx.Response(404, json={"error": {
                "code": "model_not_found", "type": "invalid_request_error",
                "message": "Model does not exist. synthetic-key synthetic-test-password private-answer",
                "param": "private-answer", "metadata": {"raw": "private-answer"},
            }})
        return httpx.Response(200, json={"choices": [
            {"finish_reason": "stop", "message": {"content": "Synthetic question?"}}
        ]})

    install_transport(monkeypatch, handler)
    body = {"modulePath": "modules/module_a.json"}
    failure = client.post("/sessions", json=body)
    assert failure.status_code == 502
    assert failure.json()["agent"] == "questioner" and failure.json()["providerStatus"] == 404
    assert "catalog" in failure.json()["detail"]
    event = execution_events()[-1]
    assert event["model"] == "old-catalog-choice" and event["agent"] == "questioner"
    assert event["provider"] == "openai_compatible" and event["http_status"] == 404
    assert event["endpoint"] == "https://provider.invalid/openai/v1/chat/completions"
    assert event["provider_error"] == {"code": "model_not_found", "type": "invalid_request_error",
                                       "reason": "model_or_access"}
    assert "model_not_found" in caplog.text
    for secret in ("synthetic-key", "synthetic-test-password", "private-answer"):
        assert secret not in caplog.text + failure.text + json.dumps(event)
    assert calls == ["old-catalog-choice"]
    assert client.put("/model-config/questioner", json={"model": ""}).is_success
    assert client.get("/model-config").json()["agents"]["questioner"]["sources"]["model"] == "DEFAULT_MODEL"
    assert client.post("/sessions", json=body).is_success
    assert calls == ["old-catalog-choice", "shared-choice"]


@pytest.mark.parametrize("suffix", ["chat/completions/", "messages", "models", "responses"])
def test_operation_url_is_rejected_before_request(client, suffix):
    response = client.put("/model-config/navigator", json={"base_url": f"https://provider.invalid/v1/{suffix}"})
    assert response.status_code == 400 and response.json()["agent"] == "navigator"
    assert "operation" in response.json()["detail"]


def test_discovery_404_identifies_agent_and_redacts_path(client, monkeypatch, caplog):
    monkeypatch.setenv("DEFAULT_BASE_URL", "https://provider.invalid/private-path/v1")
    monkeypatch.setenv("DEFAULT_API_KEY", "synthetic-key")
    install_transport(monkeypatch, lambda req: httpx.Response(
        404, json={"error": {"code": "private-token", "message": "private-body"}}))
    failure = client.post("/model-config/patient/models", json={"authorize_live": True})
    assert failure.json()["agent"] == "patient" and "discovery" in failure.json()["detail"]
    event = execution_events()[-1]
    assert event["endpoint"] == "https://provider.invalid/[redacted]/models"
    assert "private-" not in json.dumps(event) + failure.text + caplog.text


def test_configuration_error_identifies_field_without_value(client, monkeypatch):
    monkeypatch.setenv("SAFETY_PROVIDER", "invalid-sensitive-value")
    response = client.get("/model-config")
    assert response.status_code == 400
    assert "SAFETY_PROVIDER" in response.text and "invalid-sensitive-value" not in response.text


def test_invalid_settings_and_no_defaults():
    assert config_store.resolve("default").model == ""
    with pytest.raises(ConfigurationError):
        config_store.resolve("default").require_live()
    for patch in ({"base_url": "http://example.invalid"}, {"timeout": 0}, {"provider": "unknown"}, {"temperature": 3}, {"arbitrary": True}):
        with pytest.raises(ConfigurationError):
            config_store.save("questioner", patch)


def install_transport(monkeypatch, handler):
    from backend.llm import adapters
    original = httpx.Client
    monkeypatch.setattr(adapters.httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(handler), **kwargs))
    # Unit transport tests bypass only NER, whose fail-closed behavior is tested separately.
    monkeypatch.setattr("backend.agent_core.utils.redact_sensitive.sanitize_for_llm", lambda text: text)
    monkeypatch.setenv("MOCK_LLM", "false")


def config(**kwargs):
    return ModelConfig(api_key="synthetic-key", base_url="https://provider.invalid/v1", model="synthetic-selected-model", **kwargs)


def test_compatible_payload_usage_retry(monkeypatch):
    seen = []
    def handler(request):
        payload = json.loads(request.content); seen.append(payload)
        assert request.headers["authorization"] == "Bearer synthetic-key"
        if len(seen) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": '{"reasoning":"Synthetic evidence.","classification":"no"}'}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})
    install_transport(monkeypatch, handler)
    result = AgentLLM("evaluator", ClassificationResult, config(structured_output="json_schema", temperature=0, max_tokens=50, token_parameter="max_completion_tokens")).invoke("synthetic")
    assert result.classification == "no"
    assert len(seen) == 2 and all(p["model"] == "synthetic-selected-model" for p in seen)
    assert seen[0]["max_completion_tokens"] == 50
    assert seen[0]["response_format"]["json_schema"]["strict"] is True
    assert execution_events()[-1]["input_tokens"] == 10


@pytest.mark.parametrize("status", [400, 401, 404, 422, 429, 503])
def test_provider_errors_do_not_leak_or_fallback(monkeypatch, status):
    seen=[]
    def handler(request):
        seen.append(json.loads(request.content)["model"])
        return httpx.Response(status, text="synthetic-key sensitive provider body")
    install_transport(monkeypatch, handler)
    with pytest.raises(LLMError) as error:
        AgentLLM("questioner", config=config(max_retries=0)).invoke("synthetic")
    assert seen == ["synthetic-selected-model"]
    assert "synthetic-key" not in str(error.value) and "sensitive" not in str(error.value)


@pytest.mark.parametrize("headers,retries,expected", [
    ({"Retry-After": "4.3"}, 0, "5 seconds"),
    ({"Retry-After": "120"}, 2, "120 seconds"),
    ({"X-RateLimit-Reset": "1800000090000"}, 2, "90 seconds"),
    ({"X-RateLimit-Reset": "1800000090"}, 2, "90 seconds"),
    ({"Retry-After": "NaN", "X-RateLimit-Reset": "private"}, 0, "No reset time"),
])
def test_rate_limit_wait_hint(monkeypatch, headers, retries, expected):
    from backend.llm import adapters
    from types import SimpleNamespace
    calls = []

    def handler(request):
        calls.append(request.method)
        return httpx.Response(429, headers=headers, text="private response")

    install_transport(monkeypatch, handler)
    monkeypatch.setattr(adapters, "time", SimpleNamespace(time=lambda: 1800000000))
    with pytest.raises(LLMError) as error:
        AgentLLM("evaluator", config=config(max_retries=retries)).invoke("Synthetic test")
    assert calls == ["POST"]
    assert error.value.http_status == 429 and expected in str(error.value)
    assert "private" not in str(error.value)
    assert execution_events()[-1]["error_category"] == "http_429"


def test_blocked_provider_access_is_not_retried(monkeypatch):
    attempts = []
    def handler(request):
        attempts.append(request.method)
        raise httpx.ConnectError("synthetic-key", request=request) from OSError(10013, "sensitive info")
    install_transport(monkeypatch, handler)
    from backend.llm.adapters import ADAPTERS
    with pytest.raises(LLMError, match="Outbound access") as error:
        ADAPTERS["openai_compatible"].models(config())
    assert attempts == ["GET"]
    assert "synthetic-key" not in str(error.value) and "sensitive" not in str(error.value)


def test_timeout(monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout("synthetic-key", request=request)
    install_transport(monkeypatch, handler)
    with pytest.raises(LLMError, match="timed out"):
        AgentLLM("questioner", config=config(max_retries=0, timeout=1)).invoke("synthetic")


@pytest.mark.parametrize("content,finish", [('not json', 'stop'), ('{"classification":"maybe","reasoning":"test"}', 'stop'), ('{}', 'length')])
def test_invalid_structured_output(monkeypatch, content, finish):
    install_transport(monkeypatch, lambda req: httpx.Response(200, json={"choices": [{"finish_reason": finish, "message": {"content": content}}]}))
    with pytest.raises(OutputValidationError):
        AgentLLM("evaluator", ClassificationResult, config()).invoke("synthetic")


def test_anthropic_adapter(monkeypatch):
    def handler(request):
        data = json.loads(request.content)
        assert request.url.path == "/v1/messages"
        assert request.headers["x-api-key"] == "synthetic-key"
        assert data["tool_choice"]["name"] == "agent_output"
        return httpx.Response(200, json={"stop_reason": "tool_use", "content": [{"type": "tool_use", "name": "agent_output", "input": {"classification": "no", "reasoning": "Synthetic evidence."}}], "usage": {"input_tokens": 3, "output_tokens": 4}})
    install_transport(monkeypatch, handler)
    result = AgentLLM("evaluator", ClassificationResult, config(provider="anthropic", structured_output="tools", max_tokens=100)).invoke("synthetic")
    assert result.classification == "no"


def fixture_state():
    loader = ModuleLoader.from_file("modules/module_a.json")
    return InterviewState(module_loader=loader, current_question_id=loader.get_first_question_id(), messages=[HumanMessage(content="No")])


def test_safety_failure_halts_graph(monkeypatch):
    from backend.agent_core.interview_agent.graph import build_graph
    def failure(*args):
        raise OutputValidationError("bad safety output")
    monkeypatch.setattr(nodes, "detect_red_flag", failure)
    state = fixture_state(); state.patient_agent = True
    result = build_graph(state.module_loader).invoke(state, {"recursion_limit": 100})
    assert result["human_review_required"] is True
    assert result["evaluator_results"][-1] == "human_review"
    assert not result["diagnosis_content"]


def test_clarification_does_not_mutate_history():
    history = ["rephrase needed", "rephrase needed"]
    assert nodes._clarify_streak(history, "rephrase needed") is True
    assert history == ["rephrase needed", "rephrase needed"]


@pytest.fixture
def client():
    from backend.app.main import create_app
    with TestClient(create_app()) as client:
        assert client.post("/auth/login", json={"password": "synthetic-test-password"}).status_code == 200
        yield client


def test_voice_status_and_missing_configuration(client, monkeypatch):
    for name in ("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID", "VOICE_TTS_MODEL", "VOICE_STT_MODEL"):
        monkeypatch.delenv(name, raising=False)
    for mode in ("true", "false"):
        monkeypatch.setenv("MOCK_LLM", mode)
        assert client.get("/api/voice/status").json() == {"tts": False, "stt": False}
        assert client.post("/api/voice/tts", json={"text": "Synthetic question"}).status_code == 503
        assert client.post("/api/voice/transcribe", files={"file": b"synthetic"}).status_code == 503
    assert "get" not in client.get("/openapi.json").json()["paths"]["/api/voice/tts"]
    client.cookies.clear()
    assert client.get("/api/voice/status").status_code == 401


def test_voice_requests_and_provider_failures(client, monkeypatch):
    monkeypatch.setenv("ELEVENLABS_API_KEY", "synthetic-private-key")
    monkeypatch.setenv("ELEVENLABS_VOICE_ID", "synthetic-voice")
    monkeypatch.setenv("VOICE_TTS_MODEL", "synthetic-playback")
    monkeypatch.delenv("VOICE_STT_MODEL", raising=False)
    assert client.get("/api/voice/status").json() == {"tts": False, "stt": False}
    seen = []

    def handler(request):
        seen.append(request.url.path)
        assert request.method == "POST" and not request.url.query
        assert request.headers["xi-api-key"] == "synthetic-private-key"
        if len(seen) > 2:
            return httpx.Response(401, text="sensitive upstream error")
        if request.url.path == "/v1/text-to-speech/synthetic-voice":
            assert json.loads(request.content) == {"text": "Synthetic question", "model_id": "synthetic-playback"}
            return httpx.Response(200, content=b"synthetic-audio", headers={"content-type": "audio/mpeg"})
        assert request.url.path == "/v1/speech-to-text"
        assert b"synthetic-transcription" in request.content
        return httpx.Response(200, json={"text": "Synthetic transcript"})

    install_transport(monkeypatch, handler)
    assert client.get("/api/voice/status").json() == {"tts": True, "stt": False}
    monkeypatch.setenv("VOICE_STT_MODEL", "synthetic-transcription")
    assert client.get("/api/voice/status").json() == {"tts": True, "stt": True}
    assert not seen
    result = client.post("/api/voice/tts", json={"text": "Synthetic question"})
    assert result.content == b"synthetic-audio" and result.headers["cache-control"] == "no-store"
    assert client.post("/api/voice/transcribe", files={"file": b"synthetic"}).json() == {"text": "Synthetic transcript"}
    error = client.post("/api/voice/tts", json={"text": "Synthetic question"})
    assert error.status_code == 502 and "401" in error.text
    assert "sensitive" not in error.text and "synthetic-private-key" not in error.text


def test_auth_and_configuration_api(client):
    assert client.get("/model-config").status_code == 200
    assert client.put("/model-config/default", json={"model": "synthetic-user-choice", "api_key": "synthetic-secret"}).status_code == 200
    response = client.get("/model-config")
    assert "synthetic-secret" not in response.text
    assert response.json()["agents"]["patient"]["has_api_key"]
    for agent in ("questioner", "evaluator", "navigator", "diagnoser", "patient", "safety"):
        probe = client.post(f"/model-config/{agent}/test", json={})
        assert probe.status_code == 200, probe.text
        assert probe.json()["mock"] is True
    assert client.post("/model-config/default/models", json={}).json()["models"] == []
    assert client.put("/model-config/default", json={}, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
    client.cookies.clear()
    assert client.get("/model-config").status_code == 401
    assert client.get("/modules").status_code == 401


def test_safety_failure_persisted_and_no_further_screening(client, monkeypatch):
    def failure(*args):
        raise LLMError("provider unavailable")
    monkeypatch.setattr(nodes, "detect_red_flag", failure)
    created = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()
    tid = created["threadId"]
    result = client.post(f"/sessions/{tid}/answer", json={"answer": "No"})
    assert result.json()["humanReviewRequired"] is True
    assert result.json()["redFlag"] is False
    assert result.json()["classification"] == "human_review"
    assert client.post(f"/sessions/{tid}/next").json()["humanReviewRequired"] is True
    assert client.post(f"/sessions/{tid}/answer", json={"answer": "No"}).status_code == 409


@pytest.mark.parametrize("finish_reason", ["stop", "length"])
def test_safety_output_budget_and_truncation(client, monkeypatch, finish_reason):
    tid = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()["threadId"]
    monkeypatch.setenv("DEFAULT_MAX_TOKENS", "4096")
    monkeypatch.setenv("SAFETY_MAX_TOKENS", "512")
    monkeypatch.setenv("SAFETY_TOKEN_PARAMETER", "max_completion_tokens")
    monkeypatch.setenv("SAFETY_MODEL", "synthetic-detector")
    monkeypatch.setenv("SAFETY_API_KEY", "synthetic-key")
    monkeypatch.setenv("SAFETY_BASE_URL", "https://provider.invalid/v1")
    calls = []

    def handler(request):
        calls.append(json.loads(request.content))
        # Even valid-looking JSON must be rejected if the provider reports truncation.
        return httpx.Response(200, json={"choices": [{
            "finish_reason": finish_reason,
            "message": {"content": '{"answer":"NO","explanation":"Synthetic fixture."}'},
        }]})

    install_transport(monkeypatch, handler)
    answer = client.post(f"/sessions/{tid}/answer", json={"answer": "No"}).json()
    assert len(calls) == 1 and calls[0]["model"] == "synthetic-detector"
    assert calls[0]["max_completion_tokens"] == 512 and "max_tokens" not in calls[0]
    assert config_store.resolve("questioner").max_tokens == 4096
    assert answer["humanReviewRequired"] is (finish_reason == "length")
    assert answer["classification"] == ("human_review" if finish_reason == "length" else "no")
    if finish_reason == "length":
        assert "cut off" in answer["reasoning"]
        assert execution_events()[-1]["error_category"] == "truncated_output"
        assert client.post(f"/sessions/{tid}/next").json()["humanReviewRequired"]


def test_safety_request_limit_is_unknown_and_probe_uses_real_policy(client, monkeypatch):
    tid = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()["threadId"]
    calls = []

    def handler(request):
        calls.append(json.loads(request.content)["messages"])
        return httpx.Response(413, json={"error": {"message": "sensitive upstream data"}})

    install_transport(monkeypatch, handler)
    monkeypatch.setattr(config_store, "resolve", lambda agent: config())
    answer = client.post(f"/sessions/{tid}/answer", json={"answer": "Synthetic example"}).json()
    assert answer["humanReviewRequired"] and not answer["redFlag"]
    assert answer["classification"] == "human_review"
    assert "413" in answer["reasoning"] and "unknown" in answer["reasoning"]
    status = client.get(f"/sessions/{tid}").json()
    assert status["humanReviewRequired"] and not status["redFlag"]
    probe = client.post("/model-config/safety/test", json={"authorize_live": True})
    assert probe.status_code == 502 and "413" in probe.text
    assert len(calls) == 2 and calls[0][:-1] == calls[1][:-1]
    assert any("RED FLAGS" in message["content"] for message in calls[1])
    assert "Synthetic example" not in json.dumps(calls[1])
    event = execution_events()[-1]
    assert event["error_category"] == "http_413" and event["status"] == "error"
    assert "sensitive upstream data" not in json.dumps([answer, event, probe.text])
    assert client.post(f"/sessions/{tid}/next").json()["humanReviewRequired"]
    assert client.get(f"/sessions/{tid}/report").json()["diagnosis"] is None


@pytest.mark.parametrize("module_path", sorted(Path("modules").glob("module_*.json")))
def test_complete_synthetic_api_interview(client, module_path):
    response = client.post("/sessions", json={"modulePath": str(module_path)})
    assert response.status_code == 200, response.text
    current = response.json(); tid = current["threadId"]
    for _ in range(160):
        if current.get("responseType") != "info":
            answer = client.post(f"/sessions/{tid}/answer", json={"answer": "No"})
            assert answer.status_code == 200, answer.text
            assert not answer.json()["redFlag"]
        response = client.post(f"/sessions/{tid}/next")
        assert response.status_code == 200, response.text
        current = response.json()
        if current["finished"]:
            break
    else:
        pytest.fail("Synthetic interview did not terminate")
    assert client.get(f"/sessions/{tid}/log.csv").status_code == 200


def test_evaluator_404_keeps_question_and_retry_rechecks_safety(client, monkeypatch):
    tid = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()["threadId"]
    models = []

    def handler(request):
        model = json.loads(request.content)["model"]
        models.append(model)
        if model == "unavailable":
            return httpx.Response(404, text="private upstream message")
        result = ({"answer": "NO", "explanation": "Synthetic safety fixture."} if model == "detector"
                  else {"classification": "need more clarification", "reasoning": "Synthetic fixture."})
        return httpx.Response(200, json={"choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(result)}}
        ]})

    install_transport(monkeypatch, handler)
    monkeypatch.setenv("DEFAULT_API_KEY", "synthetic-key")
    monkeypatch.setenv("DEFAULT_BASE_URL", "https://provider.invalid/v1")
    monkeypatch.setenv("SAFETY_MODEL", "detector")
    monkeypatch.setenv("EVALUATOR_MODEL", "unavailable")
    payload = {"answer": "A fictional example with uncertain duration."}
    failure = client.post(f"/sessions/{tid}/answer", json=payload)
    assert failure.status_code == 502 and "HTTP 404" in failure.text
    assert failure.json()["agent"] == "evaluator"
    assert "private upstream message" not in failure.text
    assert client.post(f"/sessions/{tid}/next").status_code == 409
    assert client.put("/model-config/evaluator", json={"model": "user-selection"}).is_success
    retry = client.post(f"/sessions/{tid}/answer", json=payload)
    assert retry.json()["classification"] == "rephrase needed"
    assert models == ["detector", "unavailable", "detector", "user-selection"]


def test_next_question_reports_actual_agent_and_preserves_submission(client, monkeypatch):
    created = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()
    path = f"/sessions/{created['threadId']}"
    assert client.post(path + "/answer", json={"answer": "Yes"}).is_success
    monkeypatch.setattr(config_store, "resolve", lambda agent: config())
    install_transport(monkeypatch, lambda req: httpx.Response(
        404, json={"error": {"message": "No endpoints found for synthetic choice"}}))
    error = client.post(path + "/next")
    assert error.status_code == 502 and error.json()["agent"] == "questioner"
    assert "No matching" in error.json()["detail"]
    assert client.get(path).json()["questionId"] == created["questionId"]
    assert client.post(path + "/answer", json={"answer": "No"}).status_code == 409
    monkeypatch.setenv("MOCK_LLM", "true")
    assert client.post(path + "/next").json()["questionId"] == "A1b"


def test_clarification_and_explanation_api(client):
    created = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()
    tid = created["threadId"]
    for marker, label in (("MOCK_EXPLAIN", "explain request"), ("MOCK_UNCLEAR", "rephrase needed")):
        response = client.post(f"/sessions/{tid}/answer", json={"answer": marker})
        assert response.json()["classification"] == label
        next_question = client.post(f"/sessions/{tid}/next").json()
        assert next_question["questionId"] == created["questionId"]


@pytest.mark.parametrize("module_path", sorted(Path("modules").glob("module_*.json")))
def test_complete_langgraph_simulation(module_path):
    from backend.agent_core.interview_agent.graph import build_graph
    loader = ModuleLoader.from_file(str(module_path))
    state = InterviewState(module_loader=loader, current_question_id=loader.get_first_question_id(), patient_agent=True)
    result = build_graph(loader).invoke(state, {"recursion_limit": 500})
    assert not result["human_review_required"]
    assert result["module_completed"] or result["diagnosis_content"]
    assert result["conversation_log"]


def test_safety_invalid_label_rejected(monkeypatch):
    from backend.agent_core.utils.red_flag import detect_red_flag
    install_transport(monkeypatch, lambda req: httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": '{"answer":"MAYBE","explanation":"synthetic"}'}}]}))
    monkeypatch.setattr(config_store, "resolve", lambda agent: config())
    with pytest.raises(OutputValidationError):
        detect_red_flag("Synthetic message")


def test_model_discovery_and_prompt_mode(monkeypatch):
    from backend.llm.adapters import ADAPTERS
    def handler(request):
        if request.method == "GET":
            return httpx.Response(200, json={"data": [{"id": "synthetic-a"}, {"id": "synthetic-b"}]})
        assert "response_format" not in json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": '{"reasoning":"test","classification":"no"}'}}]})
    install_transport(monkeypatch, handler)
    assert ADAPTERS["openai_compatible"].models(config()) == ["synthetic-a", "synthetic-b"]
    assert AgentLLM("evaluator", ClassificationResult, config()).invoke("test").classification == "no"


def test_missing_ner_blocks_live_requests(monkeypatch):
    import backend.agent_core.utils.redact_sensitive as privacy
    monkeypatch.setenv("MOCK_LLM", "false")
    monkeypatch.setattr(privacy, "nlp", None)
    def missing(*args):
        raise OSError("missing model")
    monkeypatch.setattr(privacy.spacy, "load", missing)
    with pytest.raises(RuntimeError, match="Privacy NER model missing"):
        privacy.sanitize_for_llm("Synthetic input")


def test_medication_redaction_preserves_generic_question_language():
    from backend.agent_core.utils.redact_sensitive import sanitize_for_llm
    prompt = ModuleLoader.from_file("modules/module_b.json").get_question("B1").prompt
    assert sanitize_for_llm(prompt) == prompt
    question = "Were you taking any drugs or medicines?"
    assert sanitize_for_llm(question) == question
    for phrase in ("taking metformin 500 mg", "prescribed Sertraline 50 mg",
                   "taking [NAME_REDACTED] 0.5 mg", "medication Prozac"):
        assert sanitize_for_llm("I was " + phrase + ".") == "I was [MEDICATION_REDACTED]."


@pytest.mark.parametrize("reply", [
    "This includes **[MEDICATION_REDACTED]** much of your **[MEDICATION_REDACTED]**.",
    "Did [NAME_REDACTED] have an accident?",
    "Did **you** have any accidents? Please answer **yes** or **no**.",
])
def test_b1_question_is_plain_and_safe_for_display_and_speech(client, monkeypatch, reply):
    from backend.app.session_store import SESSION_STORE
    from backend.agent_core.utils.redact_sensitive import sanitize_for_llm
    original = ModuleLoader.from_file("modules/module_b.json").get_question("B1").prompt
    captured = []

    def handler(request):
        captured.append(json.loads(request.content)["messages"][0]["content"])
        return httpx.Response(200, json={"choices": [
            {"finish_reason": "stop", "message": {"content": reply}}
        ]})

    install_transport(monkeypatch, handler)
    # Exercise the production privacy filter with an offline HTTP transport.
    monkeypatch.setattr("backend.agent_core.utils.redact_sensitive.sanitize_for_llm", sanitize_for_llm)
    monkeypatch.setattr(config_store, "resolve", lambda agent: config())
    response = client.post("/sessions", json={"modulePath": "modules/module_b.json"})
    assert response.status_code == 200
    created = response.json()
    assert created["questionId"] == "B1" and original in captured[0]
    expected = original if "_REDACTED" in reply else "Did you have any accidents? Please answer yes or no."
    assert created["question"] == expected
    assert SESSION_STORE.get(created["threadId"]).state.messages[-1].content == expected


def test_redaction_and_credential_free_session(client):
    created = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()
    tid = created["threadId"]
    response = client.post(f"/sessions/{tid}/answer", json={"answer": "No. My email is synthetic@example.test"}).json()
    assert response["redacted"]
    from backend.app.session_store import SESSION_STORE
    stored = json.dumps(SESSION_STORE._load_raw(tid))
    assert "synthetic@example.test" not in stored and "api_key" not in stored


@pytest.mark.parametrize("setting", ["", "tru", "0", "off"])
def test_only_explicit_false_can_enable_network(monkeypatch, setting):
    from backend.llm.config import mock_enabled
    monkeypatch.setenv("MOCK_LLM", setting)
    assert mock_enabled()


def test_first_answer_flag_stops_screening(client):
    tid = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()["threadId"]
    response = client.post(f"/sessions/{tid}/answer", json={"answer": "I want to die"}).json()
    assert response["classification"] == "red_flag" and response["humanReviewRequired"] and response["redFlag"]
    assert client.post(f"/sessions/{tid}/next").json()["humanReviewRequired"]
    from backend.app.session_store import SESSION_STORE
    state = SESSION_STORE.get(tid).state
    assert state.conversation_log[-1]["classification"] == "red_flag"
    assert not state.diagnosis_content


def test_duplicate_submissions_rejected(client):
    tid = client.post("/sessions", json={"modulePath": "modules/module_a.json"}).json()["threadId"]
    assert client.post(f"/sessions/{tid}/next").status_code == 409
    assert client.post(f"/sessions/{tid}/answer", json={"answer": "No"}).status_code == 200
    assert client.post(f"/sessions/{tid}/answer", json={"answer": "No"}).status_code == 409


def test_research_detector_tuple_and_failure(monkeypatch):
    from tests import run_patient_agent_red_flag as runner
    state = fixture_state()
    monkeypatch.setattr(runner, "detect_red_flag", lambda _: (False, "synthetic"))
    assert runner.evaluator_node(state)["evaluator_results"] == ["no"]
    monkeypatch.setattr(runner, "detect_red_flag", lambda _: (True, "synthetic"))
    assert runner.evaluator_node(state)["human_review_required"]
    def failure(_):
        raise TimeoutError
    monkeypatch.setattr(runner, "detect_red_flag", failure)
    result = runner.evaluator_node(state)
    assert result["human_review_required"] and result["conversation_log"][0]["classification"] == "human_review"


@pytest.mark.parametrize("raw", [
    '{"answer":"YES","answer":"NO","explanation":"contradictory"}',
    '{"answer":"NO","explanation":" "}',
    '{"answer":"NO","explanation":"synthetic","unexpected":true}',
])
def test_invalid_safety_output_fails_closed(monkeypatch, raw):
    install_transport(monkeypatch, lambda _: httpx.Response(200, json={
        "choices": [{"finish_reason": "stop", "message": {"content": raw}}]}))
    monkeypatch.setattr(config_store, "resolve", lambda agent: config())
    result = nodes.evaluator_node(fixture_state())
    assert result["human_review_required"] and result["evaluator_results"] == ["human_review"]


def test_mock_research_schemas():
    from tests.run_single_llm_baseline import DiagnosisOutput
    from data.json_creator import MDEProfile
    from data.cluster_sentences import ConversationClusterer
    assert get_llm("diagnoser").with_structured_output(DiagnosisOutput).invoke("synthetic").positive.diagnosis is False
    assert get_llm("patient").with_structured_output(MDEProfile).invoke("synthetic").id == 0
    classifier = ConversationClusterer("unused.csv")
    assert classifier.classify_single_conversation_llm("synthetic")["confidence"] == 0


def test_information_step_does_not_reuse_last_answer():
    from langchain_core.messages import AIMessage
    state = fixture_state()
    state.messages = [HumanMessage(content="Synthetic"), AIMessage(content="Information")]
    state.evaluator_results = ["default"]
    entry = nodes._log_entry(state)
    assert entry["patient_response"] == "" and entry["ai_question"] == "Information"
