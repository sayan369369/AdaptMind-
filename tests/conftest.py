"""No unit test may contact a provider or use real credentials."""
import os
import pytest

os.environ["SESSION_STORE"] = "memory"
os.environ["COOKIE_SECURE"] = "false"
os.environ["MOCK_LLM"] = "true"
os.environ["LANGCHAIN_TRACING_V2"] = "false"
os.environ["LANGSMITH_TRACING"] = "false"


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch, tmp_path):
    import socket
    from cryptography.fernet import Fernet
    from backend.llm.config import config_store, AGENTS, ModelConfig
    for agent in AGENTS:
        for key in ModelConfig.model_fields:
            monkeypatch.delenv(f"{agent.upper()}_{key.upper()}", raising=False)
    monkeypatch.setenv("MOCK_LLM", "true")
    monkeypatch.setenv("APP_PASSWORD", "synthetic-test-password")
    monkeypatch.setenv("CONFIG_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setattr(config_store, "path", tmp_path / "models.enc")
    original_connect = socket.socket.connect
    def blocked(sock, address):
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1"):
            return original_connect(sock, address)  # Windows event-loop socketpair.
        raise AssertionError("External network is forbidden in offline tests")
    monkeypatch.setattr(socket.socket, "connect", blocked)
