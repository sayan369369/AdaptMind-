from __future__ import annotations

import csv
from io import StringIO
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.agent_core.interview_agent.models import ModuleLoader, InterviewState
from backend.agent_core.interview_agent.nodes import (
    questioner_node,
    should_clarify,
    navigator_node,
    should_diagnose,
    diagnoser_node,
    evaluator_node,
)
from functools import wraps
from threading import Lock

from backend.app.session_store import SESSION_STORE
from backend.agent_core.utils.redact_sensitive import sanitize_for_llm

router = APIRouter()

# Serialize mutations within each session on the single-worker research server.
_locks = [Lock() for _ in range(128)]


def serialized(handler):
    @wraps(handler)
    def locked(thread_id, **kwargs):
        with _locks[hash(thread_id) % len(_locks)]:
            return handler(thread_id=thread_id, **kwargs)
    return locked



class CreateSessionRequest(BaseModel):
    modulePath: str


class CreateSessionResponse(BaseModel):
    threadId: str
    question: str
    responseType: str
    progress: float
    questionId: str
    moduleName: str


class AnswerRequest(BaseModel):
    answer: str


class AnswerResponse(BaseModel):
    classification: str
    reasoning: str
    redFlag: bool
    humanReviewRequired: bool = False
    redFlagMessage: Optional[str] = None
    # Redaction metadata for UI
    redacted: bool = False
    originalResponse: Optional[str] = None
    redactedResponse: Optional[str] = None


class NextResponse(BaseModel):
    finished: bool = False
    humanReviewRequired: bool = False
    question: Optional[str] = None
    responseType: Optional[str] = None
    progress: Optional[float] = None
    questionId: Optional[str] = None
    moduleName: Optional[str] = None
    diagnosis: Optional[Any] = None


def _create_initial_state(loader: ModuleLoader, start_qid: str) -> InterviewState:
    return InterviewState(
        module_loader=loader,
        current_question_id=start_qid,
        messages=[],
        question_path=[],
        evaluator_results=[],
        conversation_log=[],
        module_completed=False,
        ready_for_diagnosis=False,
        diagnosis_content={},
    )


def _progress(state: InterviewState) -> float:
    current_question_num = len(state.question_path) + 1
    total_questions = len(state.module_loader.questions)
    if total_questions <= 0:
        return 0.0
    return min(current_question_num / total_questions, 1.0)


def _generate_question_for_state(state: InterviewState) -> tuple[str, str]:
    state.web_session = True
    q = state.module_loader.get_question(state.current_question_id)
    rtype = (q.responseType or "").lower()
    updates = questioner_node(state)
    state.messages = list(state.messages) + updates["messages"]
    state.evaluator_results += updates.get("evaluator_results", [])
    state.conversation_log += updates.get("conversation_log", [])
    state.awaiting_answer = rtype != "info"
    return state.messages[-1].content, rtype


@router.post("")
def create_session(req: CreateSessionRequest) -> CreateSessionResponse:
    try:
        from pathlib import Path
        from backend.llm.config import ROOT
        candidate = (ROOT / req.modulePath).resolve()
        if candidate.parent != (ROOT / "modules").resolve() or candidate.suffix != ".json":
            raise ValueError("Select a module from the module list")
        loader = ModuleLoader.from_file(str(candidate))
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid module path")

    start_qid = loader.get_first_question_id()
    state = _create_initial_state(loader, start_qid)

    question_content, rtype = _generate_question_for_state(state)
    thread_id = SESSION_STORE.create(loader, state, loader_path=str(candidate))

    return CreateSessionResponse(
        threadId=thread_id,
        question=question_content,
        responseType=rtype,
        progress=_progress(state),
        questionId=state.current_question_id,
        moduleName=state.module_loader.module.name,
    )


@router.post("/{thread_id}/answer")
@serialized
def submit_answer(thread_id: str, req: AnswerRequest) -> AnswerResponse:
    session = SESSION_STORE.get(thread_id)
    state = session.state

    from langchain_core.messages import HumanMessage
    if session.red_flag_detected or state.human_review_required:
        raise HTTPException(status_code=409, detail="Screening halted; human review required")
    if not state.awaiting_answer:
        raise HTTPException(409, "No answer is expected at this step")
    state.awaiting_answer = False
    try:
        sanitized = sanitize_for_llm(req.answer)
    except Exception:
        message = "Privacy or safety processing unavailable. Screening halted; human review required."
        state.human_review_required = True
        SESSION_STORE.save_state(thread_id, state)
        return AnswerResponse(classification="human_review", reasoning=message, redFlag=False, humanReviewRequired=True)
    human_msg = HumanMessage(content=sanitized)
    state.messages = list(state.messages) + [human_msg]

    evaluator_result = evaluator_node(state)
    state.human_review_required = evaluator_result.get("human_review_required", False)

    state.conversation_log += evaluator_result.get("conversation_log", [])
    # Store evaluator results for later navigation
    state.messages = list(state.messages) + evaluator_result["messages"]
    state.evaluator_results = list(state.evaluator_results) + evaluator_result["evaluator_results"]
    SESSION_STORE.save_state(thread_id, state)


    # A failed safety check is indeterminate. Both outcomes stop screening.
    red_flag = evaluator_result["evaluator_results"][-1] == "red_flag"
    red_flag_msg: Optional[str] = None
    if red_flag:
        red_flag_msg = evaluator_result["messages"][0].content
        SESSION_STORE.set_red_flag(thread_id, True, red_flag_msg)

    # Compute redaction info for UI (compare sanitized vs original)
    was_redacted = sanitized != (req.answer or "")

    return AnswerResponse(
        classification=evaluator_result["evaluator_results"][0] if evaluator_result["evaluator_results"] else "",
        reasoning=evaluator_result["messages"][0].content if evaluator_result.get("messages") else "",
        redFlag=red_flag,
        humanReviewRequired=state.human_review_required,
        redFlagMessage=red_flag_msg,
        redacted=was_redacted,
        originalResponse=req.answer,
        redactedResponse=sanitized if was_redacted else None,
    )


@router.post("/{thread_id}/next")
@serialized
def go_next(thread_id: str) -> NextResponse:
    session = SESSION_STORE.get(thread_id)
    state = session.state

    # If red flag was detected, mark finished similar to Streamlit path
    if session.red_flag_detected or state.human_review_required:
        return NextResponse(finished=True, humanReviewRequired=True)

    if session.diagnosis_result is not None or state.module_completed:
        return NextResponse(finished=True, diagnosis=session.diagnosis_result)
    if state.awaiting_answer or not state.evaluator_results:
        raise HTTPException(409, "Submit an answer before advancing")

    # Run navigator to determine next step
    if should_clarify(state) == "continue":
        updates = navigator_node(state)
        if "conversation_log" in updates:
            state.conversation_log += updates["conversation_log"]
        if updates.get("module_completed"):
            state.module_completed = True
        if updates.get("ready_for_diagnosis"):
            state.ready_for_diagnosis = True
        if "current_question_id" in updates:
            state.current_question_id = updates["current_question_id"]
            state.question_path = updates.get("question_path", state.question_path)
        branch = should_diagnose(state)
    else:
        branch = "continue"
    if branch == "diagnose":
        diag = diagnoser_node(state)
        state.diagnosis_content = diag.get("diagnosis_content")
        SESSION_STORE.save_state(thread_id, state)
        SESSION_STORE.set_diagnosis(thread_id, state.diagnosis_content)
        return NextResponse(
            finished=True,
            diagnosis=state.diagnosis_content,
        )
    elif branch == "end":
        SESSION_STORE.save_state(thread_id, state)
        return NextResponse(finished=True)
    else:
        question_content, rtype = _generate_question_for_state(state)
        SESSION_STORE.save_state(thread_id, state)
        return NextResponse(
            finished=False,
            question=question_content,
            responseType=rtype,
            progress=_progress(state),
            questionId=state.current_question_id,
            moduleName=state.module_loader.module.name,
        )


@router.post("/{thread_id}/finish-crisis")
@serialized
def finish_crisis(thread_id: str) -> dict:
    session = SESSION_STORE.get(thread_id)
    SESSION_STORE.set_red_flag(thread_id, True, "Screening halted; human review required")
    return {"ok": True}


@router.get("/{thread_id}")
def get_session(thread_id: str) -> dict:
    s = SESSION_STORE.get(thread_id)
    return {
        "threadId": thread_id,
        "redFlag": s.red_flag_detected,
        "humanReviewRequired": s.red_flag_detected or s.state.human_review_required,
        "moduleName": s.state.module_loader.module.name,
        "questionId": s.state.current_question_id,
        "progress": _progress(s.state),
    }


def csv_string_from_log(conversation_log: list[dict]) -> str:
    if not conversation_log:
        return ""
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=conversation_log[0].keys())
    writer.writeheader()
    writer.writerows(conversation_log)
    return buf.getvalue()


