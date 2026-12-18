from __future__ import annotations

import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

from dotenv import load_dotenv
from backend.llm.adapters import failure_category
from backend.llm.config import ConfigurationError
from backend.llm.factory import get_llm as create_llm

from backend.agent_core.utils.bmi import is_bmi_below_normal
from backend.agent_core.utils.extract_question_answer_pair import extract_question_answer_pair
from backend.agent_core.utils.redact_sensitive import sanitize_for_llm
from backend.agent_core.utils.skip_logic_module_h import module_h_ready_to_diagnose
from backend.agent_core.utils.transcribe_audio import transcribe_audio_file

# Load environment variables from .env file
load_dotenv()
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from .prompts import QUESTIONER_SYSTEM_PROMPT, EVALUATOR_SYSTEM_PROMPT, DIAGNOSER_SYSTEM_PROMPT, EXPLAIN_PROMPT, \
    CLARIFICATION_PROMPT, PATIENT_SYSTEM_PROMPT, PATIENT_USER_PROMPT
from .prompts.diagnoser import MODULE_G_DIAGNOSER_PROMPT, MODULE_F_DIAGNOSER_PROMPT

from .models import (
    InterviewState,
    ClassificationResult,
    DiagnosisResult,
    DiagnosisEvaluationOutput,
    CriteriaGroupResult,
)

from backend.agent_core.utils.red_flag import detect_red_flag

# Resolve configuration at invocation time; no provider-specific globals.
def get_llm():
    return create_llm("questioner")


def get_evaluator_llm():
    return create_llm("evaluator")


def get_structured_llm():
    return get_evaluator_llm().with_structured_output(ClassificationResult)


def get_diagnosis_llm():
    return create_llm("diagnoser").with_structured_output(DiagnosisResult)


def get_patient_llm():
    return create_llm("patient")


# ------------------------------ Global Vars ------------------------------ #
AUTO_SET_YES_AFTER = 3  # after 3 consecutive clarifies, the 4th auto-yes


# -------------------------------- Nodes ------------------------------------ #
def _present_question(text: str, original: str) -> str:
    """Keep display, speech and history in sync without reconstructing private text."""
    plain = re.sub(r"(\*{1,3}|__)(?=\S)(.+?)(?<=\S)\1", r"\2", text).strip()
    if not plain or re.search(r"\[[A-Z0-9_>]+_REDACTED\]", plain, re.IGNORECASE):
        # Use only the questionnaire, never a raw answer or a guessed medication.
        return original
    return plain


def questioner_node(state: InterviewState) -> Dict[str, Any]:
    """questioner node that presents questions, then collects user reply."""
    print("enter questioner")
    updates: Dict[str, Any] = {}
    q_a_pairs = extract_question_answer_pair(state.conversation_log, max_pairs=2)
    # 1. Build the system prompt + history
    current_question = state.module_loader.get_question(state.current_question_id)
    # Special handling for "info"-type questions (e.g. definitions or intros)
    if getattr(current_question, "responseType", "").lower() == "info":
        # show text in the console
        print("\n" + "-" * 30)
        print(current_question.prompt)
        print("-" * 30 + "\n")

        # put an AI message in history so logging/diagnosis stay consistent
        updates["messages"] = [AIMessage(content=current_question.prompt)]

        # seed a label so navigator can take branches.get("default")
        updates["evaluator_results"] = ["default"]

        return updates


    # Otherwise proceed as usual
    sys_msg = SystemMessage(content=QUESTIONER_SYSTEM_PROMPT.format(q_a_pairs=q_a_pairs ,question=current_question.prompt))

    if len(state.evaluator_results) > 0:
        if state.evaluator_results[-1] == "explain request":
            updates["conversation_log"] = [_log_entry(state)]
            patient_response = sanitize_for_llm(state.messages[-2].content) if len(state.messages) >= 2 else ""
            sys_msg = SystemMessage(
                EXPLAIN_PROMPT.format(response=patient_response, current_question=current_question.prompt))
        elif state.evaluator_results[-1] == "rephrase needed":
            updates["conversation_log"] = [_log_entry(state)]
            # Generate specific clarification using LLM based on patient's unclear response
            patient_response = sanitize_for_llm(state.messages[-2].content) if len(state.messages) >= 2 else ""
            evaluator_reasoning = sanitize_for_llm(state.messages[-1].content) if len(
                state.messages) >= 2 else "Response was unclear"

            clarification_prompt = CLARIFICATION_PROMPT.format(
                question=current_question.prompt,
                response=patient_response,
                reasoning=evaluator_reasoning
            )
            sys_msg = SystemMessage(content=clarification_prompt)

    msgs = [SystemMessage(content=sys_msg.content + (
        "\nUse plain text without Markdown. Do not include redaction markers or guess hidden details."
    ))]

    # 2. Invoke LLM to get the next question
    response = get_llm().invoke(msgs)
    response = response.model_copy(update={"content": _present_question(response.content, current_question.prompt)})
    print('\n\n' + 15 * '--' + f" Start of question {state.current_question_id}" + 15 * '--')
    if not getattr(state, "web_session", False):
        print(response.content)

    # 3. Immediately read the user's answer
    updates['messages'] = [response]
    print("exit questioner")
    # 4. Return both the LLM question and the new HumanMessage
    return updates


def patient_node(state: InterviewState):
    """
    Enhanced patient node that supports both text and audio input
    Automatically detects if input is a file path and transcribes accordingly
    """
    print("enter patient node")

    if not state.patient_agent:
        print("Respond by typing or providing audio file path:")
        user_input = input("You (or path to audio): ").strip()

        # Check if input looks like a file path
        if (user_input.startswith(('/', './', '../', '~')) or
                ('/' in user_input and Path(user_input).exists()) or
                Path(user_input).suffix.lower() in {'.mp3', '.wav', '.m4a', '.mp4', '.mpeg', '.mpga', '.webm', '.ogg',
                                                    '.flac'}):

            if os.path.exists(user_input):
                print("Transcribing audio...")
                transcribed_text = transcribe_audio_file(user_input)
                if transcribed_text:
                    result = HumanMessage(content=transcribed_text)
                else:
                    fallback_text = input("Transcription failed. Please type your response: ").strip()
                    result = HumanMessage(content=fallback_text)
            else:
                print("File not found. Assuming your input is not a path!")
                result = HumanMessage(content=user_input)
        else:
            result = HumanMessage(content=user_input)
    else:
        sys_msg = SystemMessage(content=PATIENT_SYSTEM_PROMPT)
        patient_prompt = HumanMessage(
            content=PATIENT_USER_PROMPT.format(question=state.messages[-1].content)
        )

        result = get_patient_llm().invoke([sys_msg, patient_prompt])
        result = HumanMessage(content=result.content)
    print(15 * '--' + f" End of question {state.current_question_id}" + 15 * '--' + '\n\n')
    return {'messages': [result]}


def _clarify_streak(evaluator_results: list[Any], last_result) -> bool:
    clarify_label = "rephrase needed"
    results = [*evaluator_results, last_result]
    if len(results) >= AUTO_SET_YES_AFTER and all(r == clarify_label for r in results[-AUTO_SET_YES_AFTER:]):
        return True
    else:
        return False

def should_collect_input(state: InterviewState) -> str:
    q = state.module_loader.get_question(state.current_question_id)
    return "patient" if getattr(q, "responseType", "").lower() != "info" else "navigator"

def _safety_failure_message(error):
    category = failure_category(error)
    if isinstance(error, ConfigurationError):
        detail = "Check the Red Flag Detector configuration."
    elif category == "http_413":
        detail = "The provider rejected the request size (HTTP 413). Check the safety model's token limits."
    elif category == "http_429":
        detail = "The safety provider rate limit was reached (HTTP 429)."
    elif category.startswith("http_"):
        detail = f"The safety provider returned HTTP {category[5:]}."
    elif category == "truncated_output":
        detail = "The provider cut off the safety response at a token limit. Check maximum output tokens and model context limits."
    elif category == "invalid_output":
        detail = "The safety model did not return a valid structured decision."
    elif category == "provider_error":
        detail = "The safety provider request failed."
    else:
        detail = "The safety check could not be completed."
    return f"{detail} Safety status is unknown. A clinician must review this session."


def safety_halt(state, reason=None, sanitized_answer="[withheld]", *, error=None):
    label = "human_review" if reason is None else "red_flag"
    message = reason or _safety_failure_message(error)
    entry = {
        "question_id": state.current_question_id,
        "ai_question": state.messages[-2].content if len(state.messages) >= 2 else "",
        "patient_response": sanitized_answer,
        "classification": label,
        "reasoning": message,
        "timestamp": datetime.now().isoformat(),
        "exchange_type": "safety",
    }
    return {"messages": [AIMessage(content=message)], "conversation_log": [entry],
            "evaluator_results": [label], "human_review_required": True}


def evaluator_node(state: InterviewState) -> Dict[str, Any]:
    # assume the loop-driver put the user's message in state.messages[-1]
    print("enter evaluator")
    updates: Dict[str, Any] = {}
    last_question = state.module_loader.get_question(state.current_question_id)
    patient_last_answer = state.messages[-1]

    response_text = patient_last_answer.content.strip().lower()
    response_type = getattr(last_question, "responseType", "yes_no")
    if response_type == "desctiptive":
        response_type = "descriptive"
    if response_type == "choice" and getattr(last_question, "options", "") == "yes_no":
        response_type = "yes_no"
    # Create sanitized version for LLM and output, but keep original for logic
    try:
        sanitized_response = sanitize_for_llm(patient_last_answer.content)
        safety_flag, safety_reason = detect_red_flag(sanitized_response)
    except Exception as exc:
        return safety_halt(state, error=exc)

    if safety_flag:
        return safety_halt(state, safety_reason, sanitized_response)
    if response_text == "yes" and response_type == "yes_no":
        label = "yes"
        reasoning = f"Patient gave a clear affirmative response: '{sanitized_response}'"
    elif response_text == "no" and response_type == "yes_no":
        label = "no"
        reasoning = f"Patient gave a clear negative response: '{sanitized_response}'"
    else:
        print("MAKING AN LLM CALL TO EVALUATE THE ANSWER")
        context_history = extract_question_answer_pair(log=state.conversation_log, max_pairs=5)
        prompt = EVALUATOR_SYSTEM_PROMPT.format(previous_qa_pairs=context_history, response_type=response_type
                                                , last_question=last_question.prompt,
                                                patient_last_answer=sanitized_response)
        resp = get_structured_llm().invoke([SystemMessage(content=prompt)])

        # Access Pydantic model attributes directly

        label = str(resp.classification)
        reasoning = str(resp.reasoning)

        if label == "need more clarification":
            label = "rephrase needed"
        elif label != "explain request" and label not in last_question.next:
            from backend.llm.adapters import OutputValidationError
            raise OutputValidationError("Evaluator returned a classification incompatible with this question type")

    if _clarify_streak(evaluator_results=state.evaluator_results, last_result=label):
        label = "yes"
        reasoning = f"Patient prompted a vague answer after three rounds of clarification :" \
                    f" '{sanitized_response}'"
    print("exit evaluator")

    updates['messages'] = [AIMessage(content=reasoning)]
    updates["evaluator_results"] = [label]

    return updates


def should_clarify(state: InterviewState) -> str:
    if state.evaluator_results[-1] in ("red_flag", "human_review"):
        return "halt"
    return "clarify" if state.evaluator_results[-1] in ["rephrase needed", "explain request"] else "continue"


def _log_entry(state: InterviewState) -> Dict[str, Any]:
    if state.evaluator_results[-1] == "default":
        return {"question_id": state.current_question_id, "ai_question": state.messages[-1].content,
                "patient_response": "", "classification": "default", "reasoning": "",
                "timestamp": datetime.now().isoformat(), "exchange_type": "info"}
    # Determine if this is a clarification based on previous evaluator results
    exchange_type = "clarification" if len(state.evaluator_results) > 1 and state.evaluator_results[-2] in [
        "rephrase needed", "explain request"] else "initial"

    return {
        "question_id": state.current_question_id,
        "ai_question": state.messages[-3].content if len(state.messages) >= 3 else "",  # The AI question
        "patient_response": sanitize_for_llm(state.messages[-2].content) if len(state.messages) >= 2 else "",
        "classification": state.evaluator_results[-1],
        "reasoning": state.messages[-1].content,
        "timestamp": datetime.now().isoformat(),
        "exchange_type": exchange_type,
    }


def navigator_node(state: InterviewState) -> Dict[str, Any]:
    if state.evaluator_results and state.evaluator_results[-1] in ("red_flag", "human_review"):
        return {"human_review_required": True}
    updates: Dict[str, Any] = {"conversation_log": [_log_entry(state)]}

    qid = state.current_question_id
    branches = state.module_loader.get_question(qid).next
    label = state.evaluator_results[-1].lower()
    next_qid = branches.get(label, branches.get("default"))

    if next_qid == "END_MODULE":
        updates["module_completed"] = True
    elif next_qid == "DIAGNOSTIC":
        updates["ready_for_diagnosis"] = True
    else:
        updates["current_question_id"] = next_qid
        if next_qid is None:
            raise ValueError("Module has no branch for the evaluated response")
        updates["question_path"] = [*state.question_path, next_qid]

    return updates


def should_diagnose(state: InterviewState) -> str:
    if getattr(state, "human_review_required", False) or state.module_completed:
        return "end"
    if state.ready_for_diagnosis:
        return "diagnose"
    if state.current_question_id == "L2":
        return "continue" if is_bmi_below_normal(state) else "diagnose"
    if state.current_question_id.startswith('H'):
        return "diagnose" if module_h_ready_to_diagnose(state) else "continue"
    if state.ready_for_diagnosis:
        return "diagnose"
    else:
        return "continue"


def diagnoser_node(state: InterviewState):
    """analyses the conversation log and gives a diagnosis based on the criteria"""
    if getattr(state, "human_review_required", False) or (state.evaluator_results and state.evaluator_results[-1] in ("red_flag", "human_review")):
        raise RuntimeError("Screening halted; human review required")
    print("enter diagnose node")
    criteria = state.module_loader.diagnostic_criteria

    module_name = state.module_loader.module.name
    module_id = state.module_loader.module.id

    patient_responses = {}
    for entry in state.conversation_log:
        qid = entry.get("question_id")
        classification = entry.get("classification")
        if qid and classification:
            patient_responses[qid] = classification.strip().upper()

    module_key = module_name.strip().replace(" ", "")
    module_key = module_key[0].lower() + module_key[1:]
    if module_key not in criteria:
        raise ValueError(f"No criteria found for module '{module_name}'.")

    criteria_groups = criteria[module_key]
    if not isinstance(criteria_groups, dict) or not criteria_groups:
        raise ValueError(f"No valid criteria groups found for module '{module_name}'.")

    summary = "\n".join(f"{qid}: {ans}" for qid, ans in sorted(patient_responses.items()))

    llm = create_llm("diagnoser").with_structured_output(CriteriaGroupResult)
    result = {}

    for group_name, rule_list in criteria_groups.items():
        if isinstance(rule_list, list):
            if not rule_list:
                result[group_name] = {"diagnosis": False, "timeFrame": None, "reasoning": "No criteria provided."}
                continue
            criteria_formatted = "\n".join(f"{i + 1}. {crit}" for i, crit in enumerate(rule_list))
        elif isinstance(rule_list, str):
            criteria_formatted = rule_list.strip()
        else:
            result[group_name] = {"diagnosis": False, "timeFrame": None, "reasoning": "Invalid criteria format."}
            continue

        # Use special prompts for specific modules
        if module_id == "G":
            prompt = MODULE_G_DIAGNOSER_PROMPT.format(
                summary=summary,
                group_name=group_name,
                criteria_formatted=criteria_formatted
            )
        elif module_id == "F":
            prompt = MODULE_F_DIAGNOSER_PROMPT.format(
                summary=summary,
                group_name=group_name,
                criteria_formatted=criteria_formatted
            )
        else:
            prompt = DIAGNOSER_SYSTEM_PROMPT.format(
                summary=summary,
                group_name=group_name,
                criteria_formatted=criteria_formatted,
                module_id=module_id
            )

        group_result = llm.invoke([HumanMessage(content=prompt)])

        result[group_name] = group_result.model_dump()

    return {'diagnosis_content': DiagnosisEvaluationOutput.model_validate(result)}
