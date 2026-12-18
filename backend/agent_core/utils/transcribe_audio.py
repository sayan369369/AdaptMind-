"""Optional audio transcription through a user-configured compatible endpoint."""
import os
import httpx
from backend.llm.config import mock_enabled, ModelConfig, ConfigurationError

def transcribe_audio_file(file_path: str) -> str:
    if mock_enabled():
        raise ConfigurationError("Audio transcription is disabled in offline mode")
    config = ModelConfig(api_key=os.getenv("AUDIO_API_KEY", ""), base_url=os.getenv("AUDIO_BASE_URL", ""), model=os.getenv("AUDIO_MODEL", ""))
    config.require_live()
    try:
        with open(file_path, "rb") as audio, httpx.Client(timeout=config.timeout, follow_redirects=False) as client:
            response = client.post(config.base_url + "/audio/transcriptions", headers={"Authorization": "Bearer " + config.api_key.get_secret_value()}, files={"file": audio}, data={"model": config.model, "response_format": "text"})
            response.raise_for_status()
            return response.text.strip()
    except httpx.HTTPError:
        raise RuntimeError("Audio transcription failed; check configured endpoint and model") from None
