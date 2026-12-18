from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.llm.config import AGENTS, config_store, mock_enabled
from backend.llm.factory import AgentLLM, discover_models, execution_events

router = APIRouter()


class ProbeRequest(BaseModel):
    authorize_live: bool = False


class ConnectivityResult(BaseModel):
    ok: bool


@router.get("")
def read_configuration():
    return config_store.public()


@router.put("/{agent}")
def save_configuration(agent: str, settings: dict):
    config_store.save(agent, settings)
    return {"ok": True}


@router.post("/{agent}/models")
def available_models(agent: str, req: ProbeRequest):
    if mock_enabled():
        return {"models": [], "mock": True, "message": "Offline mode: enter a model ID manually; no provider contacted"}
    if not req.authorize_live:
        raise HTTPException(400, "Authorize the provider request first")
    config = config_store.resolve(agent)
    if not config.base_url or not config.api_key.get_secret_value():
        raise HTTPException(400, "Save the API key and base URL first")
    return {"models": discover_models(agent, config), "mock": False}


@router.post("/{agent}/test")
def test_connection(agent: str, req: ProbeRequest):
    if agent not in AGENTS:
        raise HTTPException(400, "Unknown agent")
    if not mock_enabled() and not req.authorize_live:
        raise HTTPException(400, "Authorize the live synthetic test first")
    # Exercise the real agent schema where applicable, with synthetic content only.
    from backend.agent_core.interview_agent.models import ClassificationResult, CriteriaGroupResult
    from backend.agent_core.utils.red_flag import detect_red_flag
    from backend.agent_core.utils.bmi import BmiResult
    schema = {"evaluator": ClassificationResult, "diagnoser": CriteriaGroupResult,
              "navigator": BmiResult}.get(agent)
    llm = AgentLLM(agent)
    if agent == "safety":
        # A schema-only probe can fit a provider limit that rejects the actual policy.
        # Never replay a real session or use this probe to clear a review requirement.
        detect_red_flag("I started a new drawing class this week and enjoy it.")
    elif schema:
        llm.with_structured_output(schema).invoke("Synthetic connectivity test. No symptoms or risk reported. Return an example matching the required schema.")
    else:
        llm.invoke("Synthetic connectivity test. Reply with a brief greeting.")
    return {"ok": True, "mock": mock_enabled(), "message": "Offline fixture passed" if mock_enabled() else "Selected model returned a valid response", "execution": execution_events()[-1]}


@router.get("/usage/events")
def usage_events():
    return {"events": execution_events()}
