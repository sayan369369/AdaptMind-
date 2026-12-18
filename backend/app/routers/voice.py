"""Optional web speech services. Never put interview text into a URL."""
import os
from urllib.parse import quote

import httpx
from fastapi import APIRouter, File, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from backend.llm.config import mock_enabled

router = APIRouter()


def _setting(name):
    return os.getenv(name, "").strip()


def _unavailable(kind, voice_id=None):
    if mock_enabled():
        return "Cloud voice services are disabled in offline mode."
    required = ["ELEVENLABS_API_KEY", f"VOICE_{kind}_MODEL"]
    if kind == "TTS" and not voice_id:
        required.append("ELEVENLABS_VOICE_ID")
    missing = [name for name in required if not _setting(name)]
    if missing:
        return "Set " + ", ".join(missing) + " in .env and restart the backend."
    return None


@router.get("/voice/status")
def voice_status():
    """Configuration check only. No speech provider requests or secrets."""
    return {"tts": _unavailable("TTS") is None, "stt": _unavailable("STT") is None}


def _require_config(kind, voice_id=None):
    reason = _unavailable(kind, voice_id)
    if reason:
        raise HTTPException(503, reason)


def _post(path, **kwargs):
    try:
        with httpx.Client(timeout=60, trust_env=False, follow_redirects=False) as client:
            response = client.post(
                "https://api.elevenlabs.io/v1/" + path,
                headers={"xi-api-key": _setting("ELEVENLABS_API_KEY")},
                **kwargs,
            )
    except httpx.TimeoutException:
        raise HTTPException(504, "Speech service timed out. You can continue by typing.") from None
    except (httpx.HTTPError, UnicodeError):
        raise HTTPException(502, "Could not connect to the speech service.") from None
    if not response.is_success:
        raise HTTPException(502, f"Speech service returned HTTP {response.status_code}. Check access and voice settings.")
    return response


class SpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=10000)
    voiceId: str | None = None


@router.post("/voice/tts")
def tts(body: SpeechRequest):
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "Text is required.")
    voice_id = (body.voiceId or "").strip() or _setting("ELEVENLABS_VOICE_ID")
    _require_config("TTS", voice_id)
    result = _post("text-to-speech/" + quote(voice_id, safe=""),
                   json={"text": text, "model_id": _setting("VOICE_TTS_MODEL")})
    if not result.content or not result.headers.get("content-type", "").startswith("audio/"):
        raise HTTPException(502, "The speech service returned no playable audio.")
    return Response(result.content, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.post("/voice/transcribe")
def transcribe(file: UploadFile = File(...)):
    _require_config("STT")
    limit = 20 * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "Recording exceeds 20 MB. Try a shorter answer.")
    if not data:
        raise HTTPException(400, "Empty audio recording.")
    result = _post("speech-to-text", data={"model_id": _setting("VOICE_STT_MODEL")},
                   files={"file": ("recording.webm", data, "audio/webm")})
    try:
        text = result.json().get("text")
    except (ValueError, AttributeError):
        raise HTTPException(502, "Invalid speech service response.") from None
    if not isinstance(text, str) or not text.strip():
        raise HTTPException(422, "No speech detected. Try again or type your answer.")
    return {"text": text.strip()}
