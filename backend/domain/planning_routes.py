from fastapi import APIRouter, Depends, Path

from core.access import allow
from core.db import transaction
from core.jobs import enqueue
from domain import feedback, profiles, recommendations, route_catalog
from domain.contracts import Code, FeedbackInput, ProfileInput, RecommendationInput

router = APIRouter(tags=["偏好、建议与骑后反馈"])


@router.get("/profiles/{code}")
def get_profile(code: Code, _=Depends(allow())):
    with transaction() as conn:
        return profiles.profile_for(conn, code)


@router.post("/profiles/{code}")
def change_profile(code: Code, body: ProfileInput, _=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return profiles.set_profile(conn, code, body.model_dump(mode="json"))


@router.get("/profiles/{code}/feedback")
def profile_feedback(code: Code, _=Depends(allow())):
    with transaction() as conn:
        profiles.profile_for(conn, code)
        return {"feedback": feedback.list_feedback(conn, code)}


@router.post("/recommendations", status_code=202)
def schedule_recommendation(body: RecommendationInput, _=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        profiles.profile_for(conn, body.profile_code)
        route_catalog.route_for(conn, body.route_code)
        return enqueue(conn, "night-supply:plan", body.model_dump(mode="json"))


@router.get("/recommendations/{run_id}")
def read_recommendation(run_id: int = Path(gt=0), _=Depends(allow())):
    with transaction() as conn:
        return recommendations.read_run(conn, run_id)


@router.post("/recommendations/{run_id}/feedback", status_code=201)
def feedback_event(body: FeedbackInput, run_id: int = Path(gt=0), _=Depends(allow("operator", "admin"))):
    with transaction() as conn:
        return feedback.record_feedback(conn, run_id, body)
