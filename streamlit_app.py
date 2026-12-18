import os
import uuid
from pathlib import Path
from io import StringIO

import streamlit as st
st.set_page_config(page_title="Structured Clinical Interview", page_icon=":material/clinical_notes:", layout="centered")
from dotenv import load_dotenv

from langchain_core.messages import HumanMessage, AIMessage
from backend.agent_core.interview_agent.models import ModuleLoader, InterviewState
from backend.agent_core.interview_agent.nodes import (
    questioner_node,
    should_clarify,
    navigator_node,
    should_diagnose,
    diagnoser_node,
    evaluator_node,
)
from backend.agent_core.utils.styling import apply_custom_styling

# ----------------------------- Setup / Utilities ----------------------------- #
load_dotenv()

REPORTS_DIR = Path("reports")
REPORTS_DIR.mkdir(exist_ok=True)
MODULES_DIR = Path("modules")


def check_password():    
    if st.session_state.get("password_correct", False):
        return True
    
    st.title("🗣️ Structured Clinical Interview - Access Required")
    st.markdown("This application requires a password to access.")
    
    if not os.getenv("APP_PASSWORD"):
        st.error("❌ **Configuration Error**: APP_PASSWORD not set in environment variables.")
        st.info("For administrators: Please set the APP_PASSWORD environment variable.")
        st.stop()
    
    password_input = st.text_input(
        "Password", 
        type="password", 
        key="password",
        help="Enter the application password to continue"
    )
    
    if st.button("Access Application", key="login_button", type="primary", width="stretch"):
        if password_input == os.getenv("APP_PASSWORD", ""):
            st.session_state["password_correct"] = True
            st.rerun()
        else:
            st.session_state["password_correct"] = False
    
    if st.session_state.get("password_correct") is False:
        st.error("❌ Password incorrect. Please try again.")
    
    st.markdown("---")
    st.markdown("*Contact the administrator if you need access to this application.*")
    
    return False


def ensure_api_key():
    from backend.llm.config import config_store, mock_enabled, ConfigurationError
    if mock_enabled():
        st.info("Offline mock mode. Synthetic responses only; no provider requests are sent.")
    else:
        try:
            for agent in ("questioner", "evaluator", "diagnoser", "safety"):
                config_store.resolve(agent).require_live()
        except ConfigurationError as exc:
            st.error(str(exc))
            st.info("Configure agents in the React Model Configuration page or in .env.")
            st.stop()
    st.caption("Research screening only. A qualified clinician must review all results.")
    st.link_button("Open model configuration application", os.getenv("CONFIG_UI_URL", "http://localhost:8000"))


def list_available_modules():
    import json
    if not MODULES_DIR.exists():
        return []
    files = sorted(MODULES_DIR.glob("module_*.json"))
    items = []
        
    excluded_files = ["module_o.json"]
    
    for f in files:
        if f.name in excluded_files:
            continue
            
        try:
            with open(f, 'r', encoding='utf-8') as file:
                data = json.load(file)
                module_id = data.get("module", {}).get("id", "")
                module_name = data.get("module", {}).get("name", "")
                
                if module_id and module_name:
                    display_text = f"{module_id} - {module_name}"
                    items.append((display_text, str(f)))
        except (json.JSONDecodeError, KeyError, FileNotFoundError):
            letter = f.stem.split("_")[-1]
            items.append((letter.upper(), str(f)))
    
    return items


def make_thread_id() -> str:
    return f"session_{uuid.uuid4().hex[:8]}"


def create_initial_state(loader: ModuleLoader, start_qid: str) -> InterviewState:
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


def generate_questioner_question(state: InterviewState) -> AIMessage:
    q = state.module_loader.get_question(state.current_question_id)
    st.session_state.current_response_type = q.responseType.lower()
    state.web_session = True
    updates = questioner_node(state)
    state.messages = list(state.messages) + updates["messages"]
    state.evaluator_results += updates.get("evaluator_results", [])
    state.conversation_log += updates.get("conversation_log", [])
    return state.messages[-1]


def apply_navigator_updates(state: InterviewState, updates: dict) -> InterviewState:
    if "conversation_log" in updates:
        state.conversation_log += updates["conversation_log"]
    if "module_completed" in updates:
        state.module_completed = updates["module_completed"]
    if "ready_for_diagnosis" in updates:
        state.ready_for_diagnosis = updates["ready_for_diagnosis"]
    if "current_question_id" in updates:
        state.current_question_id = updates["current_question_id"]
        state.question_path = updates.get("question_path", state.question_path)
    return state


def save_conversation_log(conversation_log: list[dict], thread_id: str) -> Path:
    import csv

    path = REPORTS_DIR / f"{thread_id}.csv"
    if conversation_log:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=conversation_log[0].keys())
            writer.writeheader()
            writer.writerows(conversation_log)
    return path


def csv_string_from_log(conversation_log: list[dict]) -> str:
    if not conversation_log:
        return ""
    import csv

    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=conversation_log[0].keys())
    writer.writeheader()
    writer.writerows(conversation_log)
    return buf.getvalue()


def _prettify_group_title(name: str) -> str:
    """Make raw group keys more readable for display."""
    if not isinstance(name, str):
        return str(name)
    pretty = name.replace("_", " ").replace("-", " ").strip()
    if not pretty:
        return name
    return pretty[:1].upper() + pretty[1:]


def display_evaluator_feedback(evaluator_result: dict, user_answer: str):
    if not evaluator_result:
        return
    
    # Extract the classification and reasoning
    classification = evaluator_result.get("evaluator_results", [""])[0] if evaluator_result.get("evaluator_results") else ""
    reasoning_msg = evaluator_result.get("messages", [None])[0]
    if classification in ("red_flag", "human_review"):
        reasoning = st.session_state.red_flag_message
    else:
        reasoning = reasoning_msg.content if reasoning_msg else "No reasoning provided"
    
    if classification == "human_review":
        st.error("Safety evaluation unavailable. Screening stopped for human review.")
    elif classification == "red_flag":
        st.error("Safety concern detected. Screening stopped for human review.")
    elif classification == "yes":
        st.success("✅ **Evaluator Decision: YES** - Answer accepted")
    elif classification == "no":
        st.success("❌ **Evaluator Decision: NO** - Answer accepted")
    elif classification == "explain request":
        st.info("❓ **Evaluator Decision: EXPLAIN REQUEST** - Patient needs explanation")
    elif classification == "rephrase needed":
        st.warning("🤔 **Evaluator Decision: NEEDS CLARIFICATION** - Response unclear")
    else:
        st.info(f"ℹ️ **Evaluator Decision: {classification.upper()}**")
    
    # Show user's answer and evaluator reasoning
    with st.expander("📝 See evaluator analysis", expanded=False):
        st.write(f"**Your answer:** \"{user_answer}\"")
        st.write(f"**evaluator reasoning:** {reasoning}")
        
    st.markdown("---")


# --------------------------------- UI State ---------------------------------- #
if "thread_id" not in st.session_state:
    st.session_state.thread_id = make_thread_id()

if "loader" not in st.session_state:
    st.session_state.loader = None

if "state" not in st.session_state:
    st.session_state.state = None

if "awaiting_answer" not in st.session_state:
    st.session_state.awaiting_answer = False

if "last_question" not in st.session_state:
    st.session_state.last_question = ""

if "finished" not in st.session_state:
    st.session_state.finished = False

if "diagnosis_result" not in st.session_state:
    st.session_state.diagnosis_result = None

if "answer_input" not in st.session_state:
    st.session_state.answer_input = ""

if "clear_answer" not in st.session_state:
    st.session_state.clear_answer = False

if "red_flag_detected" not in st.session_state:
    st.session_state.red_flag_detected = False

# App state: "asking_question" or "showing_feedback"
if "app_state" not in st.session_state:
    st.session_state.app_state = "asking_question"


# ----------------------------------- UI -------------------------------------- #

apply_custom_styling()

# Password protection - check before showing main app
if not check_password():
    st.stop()

st.title("Structured Clinical Interview")

# Show subtitle only when interview hasn't started
if st.session_state.loader is None or st.session_state.state is None:
    st.markdown("This is a structured diagnostic interview traditionally administered by clinicians. With this platform, we are automating the interview using an agentic AI system. The goal is to make the assessment process faster, more scalable, and easier to use, while maintaining clinical rigor and reliability.")
    st.markdown("⚠️ This is currently a proof of concept and should not be considered a replacement for diagnosis or evaluation by a qualified human clinician.")
    st.markdown("We strongly encourage users not to share personal or sensitive information on this platform.")

ensure_api_key()

modules = list_available_modules()
if not modules:
    st.error("❌ No modules found in the `modules/` directory.")
    st.info("Expected module files like `module_a.json`, `module_d.json`, etc.")
    st.info("Please check that the modules directory exists and contains valid module files.")
    
    # Show what files we did find in the modules directory
    if MODULES_DIR.exists():
        files_found = list(MODULES_DIR.glob("*"))
        if files_found:
            st.write("Files found in modules directory:")
            for f in files_found[:10]:  # Show first 10 files
                st.write(f"- {f.name}")
    else:
        st.write(f"Modules directory does not exist: {MODULES_DIR}")
    
    st.stop()

with st.sidebar:
    st.header("Setup")
    module_options = [m[0] for m in modules]
    selected_module = st.selectbox("Select module", module_options, index=0)
    selected_path = dict(modules)[selected_module]    

    if st.button("Start / Reset Interview", type="primary"):
        loader = ModuleLoader.from_file(selected_path)
        start_qid = loader.get_first_question_id()
        st.session_state.loader = loader
        st.session_state.state = create_initial_state(loader, start_qid)
        st.session_state.awaiting_answer = False
        st.session_state.last_question = ""
        st.session_state.finished = False
        st.session_state.diagnosis_result = None
        st.session_state.latest_evaluator_result = None  # Clear evaluator results
        st.session_state.red_flag_detected = False  # Reset red flag state
        st.session_state.red_flag_message = ""
        st.session_state.thread_id = make_thread_id()
        st.session_state["answer_input"] = ""
        st.session_state["clear_answer"] = True
        st.rerun()
    
    # Add spacer to push content to bottom
    st.markdown("<br>" * 20, unsafe_allow_html=True)
    
    # Add content at the bottom of the sidebar
    st.markdown("---")
    st.markdown(
        "Give feedback: [Feedback Form](https://docs.google.com/forms/d/1kwnEcoh_XnVidUVthPu66d3Wr2w8beN3ywQ8NvkLmMQ/edit)"
    )

if st.session_state.loader is None or st.session_state.state is None:
    st.info("Select a module in the sidebar and click 'Start / Reset Interview'.")
    st.stop()

state: InterviewState = st.session_state.state

if st.session_state.finished:
    if st.session_state.red_flag_detected:
        st.error("Routine screening has stopped. A qualified clinician must review this session.")
        st.write(st.session_state.red_flag_message)
        if state.evaluator_results[-1] == "red_flag":
            st.info("If you are in immediate danger, contact local emergency services.")

        # Add feedback section even for red flag cases
        st.markdown("---")
        st.markdown("### Help Us Improve")
        st.markdown("Your feedback helps us make this tool better for everyone.")
        if st.button("📝 Share Your Feedback", type="secondary", width="stretch", key="red_flag_feedback"):
            st.markdown("Please visit: [https://docs.google.com/forms/d/1kwnEcoh_XnVidUVthPu66d3Wr2w8beN3ywQ8NvkLmMQ/edit](https://docs.google.com/forms/d/1kwnEcoh_XnVidUVthPu66d3Wr2w8beN3ywQ8NvkLmMQ/edit)")
    else:
        st.success("Interview completed.")

    if st.session_state.diagnosis_result is not None and not st.session_state.red_flag_detected:
        st.subheader("Diagnosis")
        diag_data = st.session_state.diagnosis_result.model_dump()
        total = len(diag_data)
        met = [k for k, v in diag_data.items() if v.get("diagnosis") is True]
        not_met = [k for k, v in diag_data.items() if v.get("diagnosis") is not True]

        if total > 0 and len(not_met) == 0:
            st.success("Meets all required criteria based on interview responses.")
        else:
            st.info("Does not meet all required criteria based on interview responses.")

        for group_name, group_result in diag_data.items():
            title = _prettify_group_title(group_name)
            st.markdown(f"### {title}")
            st.markdown(f"- **Result**: {'Met' if group_result.get('diagnosis') else 'Not met'}")
            
            # Show timeFrame if present
            timeframe = group_result.get("timeFrame")
            if timeframe:
                st.markdown(f"- **Time frame**: {timeframe}")
            
            # Show Module F specific field: fearRestricted
            fear_restricted = group_result.get("fearRestricted")
            if fear_restricted is not None:
                restriction_text = "Yes - Limited to speaking/performing in public" if fear_restricted else "No - Broader social situations"
                st.markdown(f"- **Fear restriction**: {restriction_text}")
            
            # Show Module G specific fields: insight and ticRelated
            insight = group_result.get("insight")
            if insight:
                st.markdown(f"- **Insight level**: {insight}")
            
            tic_related = group_result.get("ticRelated")
            if tic_related is not None:
                tic_text = "Yes" if tic_related else "No"
                st.markdown(f"- **Tic-related**: {tic_text}")
            
            st.markdown("- **Reasoning**:")
            st.write(group_result.get("reasoning", ""))
            st.markdown("---")
    
    csv_data = csv_string_from_log(state.conversation_log)
    st.download_button(
        "Download conversation log (CSV)",
        data=csv_data,
        file_name=f"{st.session_state.thread_id}.csv",
        mime="text/csv",
    )
    
    # Additional feedback section on completion page (only for non-red-flag cases)
    if not st.session_state.red_flag_detected:
        st.markdown("---")
        st.markdown("### Help Us Improve")
        st.markdown("Your feedback helps us make this tool better for everyone.")
        if st.button("📝 Share Your Feedback", type="secondary", width="stretch"):
            st.markdown("Please visit: [https://docs.google.com/forms/d/1kwnEcoh_XnVidUVthPu66d3Wr2w8beN3ywQ8NvkLmMQ/edit](https://docs.google.com/forms/d/1kwnEcoh_XnVidUVthPu66d3Wr2w8beN3ywQ8NvkLmMQ/edit)")
    
    st.stop()

if not st.session_state.awaiting_answer:
    question_msg = generate_questioner_question(state)
    st.session_state.last_question = question_msg.content  # stores for display/logging

    st.session_state.awaiting_answer = True

if st.session_state.current_response_type == "info":
    st.write(st.session_state.last_question)
    if st.button("Continue"):
        st.session_state.state = apply_navigator_updates(state, navigator_node(state))
        st.session_state.awaiting_answer = False
        st.rerun()
    st.stop()


st.markdown("---")

# Progress tracking
if st.session_state.state:
    current_question_num = len(st.session_state.state.question_path) + 1
    current_qid = st.session_state.state.current_question_id
    total_questions = len(st.session_state.state.module_loader.questions)
    
    col1, col2 = st.columns([2, 1])
    with col1:
        st.subheader(f"Question #{current_question_num}")
    with col2:        
        progress = min(current_question_num / total_questions, 1.0)
        st.metric("Progress", f"{progress:.0%}")
        
    st.progress(progress, text=f"Questions asked: {current_question_num} (approx. progress)")
        
    st.caption(f"Question ID: {current_qid} | Module: {st.session_state.state.module_loader.module.name}")
    
    st.write(st.session_state.last_question)
else:
    st.subheader("Question")
    st.write(st.session_state.last_question)

if st.session_state.get("clear_answer"):
    st.session_state.answer_input = ""
    st.session_state.clear_answer = False

# Display evaluator results from the previous answer
if st.session_state.get("latest_evaluator_result"):
    display_evaluator_feedback(
        st.session_state.latest_evaluator_result["evaluator_data"], 
        st.session_state.latest_evaluator_result["user_answer"]
    )
    
    # Show appropriate button based on red flag detection
    if st.session_state.red_flag_detected:
        if st.button("View review notice", width="stretch", type="primary"):
            # Red flag detected - finish interview and show crisis alert
            st.session_state.finished = True
            save_conversation_log(state.conversation_log, st.session_state.thread_id)
            st.session_state.latest_evaluator_result = None
            st.rerun()
    else:
        if st.button("Next Question", width="stretch", type="primary"):
            # Run navigator to determine next step (this sets ready_for_diagnosis if needed)
            if should_clarify(state) == "continue":
                updates = navigator_node(state)
                state = apply_navigator_updates(state, updates)
            
            # Update session state with the modified state
            st.session_state.state = state

            # Check if we should diagnose or end the interview
            branch = should_diagnose(state) if should_clarify(state) == "continue" else "continue"
            if branch == "diagnose":
                diag = diagnoser_node(state)
                state.diagnosis_content = diag.get("diagnosis_content")
                st.session_state.diagnosis_result = state.diagnosis_content
                save_conversation_log(state.conversation_log, st.session_state.thread_id)
                st.session_state.finished = True
                st.session_state["clear_answer"] = True
                st.session_state.latest_evaluator_result = None
                st.rerun()

            elif branch == "end":
                save_conversation_log(state.conversation_log, st.session_state.thread_id)
                st.session_state.finished = True
                st.session_state["clear_answer"] = True
                st.session_state.latest_evaluator_result = None
                st.rerun()

            else:
                # Clear feedback and continue to next question
                st.session_state.latest_evaluator_result = None
                st.session_state.awaiting_answer = False
                st.session_state.clear_answer = True
                st.rerun()
    
    # Hide the input buttons when showing feedback
    st.stop()

# Show quick Yes/No only for non-descriptive types
if st.session_state.current_response_type not in ["descriptive", "quantity", "choice"]:

    st.markdown("**Quick responses:**")
    col1, col2 = st.columns([1, 1])

    with col1:
        yes_clicked = st.button("Yes", width="stretch", type="secondary")
    with col2:
        no_clicked = st.button("No", width="stretch", type="secondary")
else:
    yes_clicked = no_clicked = False


user_input = st.text_area("Your answer", height=120, key="answer_input")

col3, col4 = st.columns([1, 1])

with col3:
    submit_clicked = st.button("Submit answer", width="stretch")
with col4:
    cancel_clicked = st.button("Cancel / Reset", width="stretch")

if cancel_clicked:
    st.session_state.awaiting_answer = False
    st.session_state["clear_answer"] = True
    st.rerun()

# Handle button clicks - Yes/No buttons or Submit button
answer = ""
if yes_clicked:
    answer = "Yes"
elif no_clicked:
    answer = "No"
elif submit_clicked:
    answer = st.session_state["answer_input"].strip()
    if not answer:
        st.warning("Please enter an answer before submitting.")
        st.stop()
    

if answer:
    human_msg = HumanMessage(content=answer)
    state.messages = list(state.messages) + [human_msg]

    evaluator_result = evaluator_node(state)
    
    # Store evaluator results for display
    st.session_state.latest_evaluator_result = {
        "evaluator_data": evaluator_result,
        "user_answer": answer
    }
    
    state.messages = list(state.messages) + evaluator_result["messages"]
    state.evaluator_results = list(state.evaluator_results) + evaluator_result["evaluator_results"]

    state.conversation_log += evaluator_result.get("conversation_log", [])
    # Check if the latest evaluator result is a red flag
    if evaluator_result["evaluator_results"] and evaluator_result["evaluator_results"][0].lower() in ("red_flag", "human_review"):
        st.session_state.red_flag_detected = True
        st.session_state.red_flag_message = evaluator_result["messages"][0].content
        state.human_review_required = True
        # Don't immediately finish - let the evaluator feedback show first
        # The interview will be marked as finished when user sees the feedback

    # Update session state with the modified state (but don't run navigator yet)
    st.session_state.state = state

    # Always rerun to show the feedback
    st.rerun()
