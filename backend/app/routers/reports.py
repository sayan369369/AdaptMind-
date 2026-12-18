from fastapi import APIRouter, Response

from .sessions import csv_string_from_log
from backend.app.session_store import SESSION_STORE

router = APIRouter()


@router.get("/{thread_id}/report")
def screening_report(thread_id: str):
    from backend.llm.config import mock_enabled
    session = SESSION_STORE.get(thread_id)
    return {"threadId": thread_id, "screeningOnly": True, "clinicianReviewRequired": True,
            "humanReviewRequired": session.red_flag_detected or session.state.human_review_required,
            "mock": mock_enabled(), "diagnosis": session.diagnosis_result,
            "conversation": session.state.conversation_log}


@router.get("/{thread_id}/log.csv")
def download_log(thread_id: str):
    session = SESSION_STORE.get(thread_id)
    csv_data = csv_string_from_log(session.state.conversation_log)
    headers = {"Content-Disposition": f"attachment; filename={thread_id}.csv"}
    return Response(content=csv_data, media_type="text/csv", headers=headers)


