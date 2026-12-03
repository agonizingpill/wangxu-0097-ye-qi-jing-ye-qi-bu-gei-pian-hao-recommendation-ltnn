from fastapi import APIRouter, Depends, Path, Query, Request
from pydantic import AwareDatetime

from core.access import allow
from core.db import transaction
from core.errors import DomainError
from domain import adjudication, feedback
from domain.contracts import AdjudicationInput, Code, FeedbackInput

router = APIRouter(tags=["领骑补报、裁定与计票核对"])


def _header_rider(request: Request) -> str | None:
    return request.headers.get("x-rider-code") or request.headers.get("x-rider")


@router.post("/recommendations/{run_id}/feedback", status_code=201)
def submit_feedback(
    body: FeedbackInput,
    request: Request,
    run_id: int = Path(gt=0),
    user=Depends(allow("operator", "admin")),
):
    rider_code = body.rider_identity(user["username"], _header_rider(request))
    with transaction() as conn:
        return feedback.record_feedback(conn, run_id, body, rider_code, user)


@router.post("/recommendations/{run_id}/stops/{stop_code}/adjudication")
@router.post("/recommendations/{run_id}/feedback/{stop_code}/adjudication")
@router.post("/recommendations/{run_id}/feedback/{stop_code}/adjudicate")
@router.post("/recommendations/{run_id}/stops/{stop_code}/adjudicate")
def adjudicate_stop_path(
    body: AdjudicationInput,
    run_id: int = Path(gt=0),
    stop_code: Code = Path(),
    user=Depends(allow("operator", "admin")),
):
    if body.stop_code is not None and body.stop_code != stop_code:
        raise DomainError(422, "路径与请求体中的站点不一致")
    with transaction() as conn:
        return adjudication.adjudicate(conn, run_id, stop_code, body, user)


@router.post("/recommendations/{run_id}/adjudications")
@router.post("/recommendations/{run_id}/feedback/adjudicate")
def adjudicate_run_group(
    body: AdjudicationInput,
    run_id: int = Path(gt=0),
    user=Depends(allow("operator", "admin")),
):
    if body.stop_code is None:
        raise DomainError(422, "裁定需要在请求体中给出 stop_code")
    with transaction() as conn:
        return adjudication.adjudicate(conn, run_id, body.stop_code, body, user)


@router.get("/recommendations/{run_id}/feedback")
def list_run_feedback(run_id: int = Path(gt=0), _user=Depends(allow())):
    with transaction() as conn:
        run = conn.execute(
            "SELECT id FROM recommendation_runs WHERE id=%s", (run_id,)
        ).fetchone()
        if run is None:
            raise DomainError(404, "补给建议不存在")
        rows = conn.execute(
            """
            SELECT f.*, a.id AS adjudication_id, a.winning_vote_id,
                   a.winner_rider_code, a.winner_verdict, a.decided_by,
                   a.created_at AS adjudicated_at
            FROM rider_feedback f
            LEFT JOIN feedback_adjudications a
                ON a.run_id=f.run_id AND a.stop_code=f.stop_code
            WHERE f.run_id=%s
            ORDER BY f.stop_code, f.id
            """,
            (run_id,),
        ).fetchall()
    return {"run_id": run_id, "feedback": rows}


@router.post("/adjudications")
def adjudicate_group(body: AdjudicationInput, user=Depends(allow("operator", "admin"))):
    if body.run_id is None or body.stop_code is None:
        raise DomainError(422, "裁定需要给出 run_id 与 stop_code")
    with transaction() as conn:
        return adjudication.adjudicate(conn, body.run_id, body.stop_code, body, user)


@router.get("/recommendations/{run_id}/scoring")
@router.get("/recommendations/{run_id}/feedback-accounting")
def read_scoring(run_id: int = Path(gt=0), _user=Depends(allow())):
    with transaction() as conn:
        run = conn.execute(
            "SELECT id, feedback_accounting FROM recommendation_runs WHERE id=%s",
            (run_id,),
        ).fetchone()
    if run is None:
        raise DomainError(404, "补给建议不存在")
    accounting = run["feedback_accounting"]
    return {
        "run_id": run_id,
        "scoring": accounting,
        "feedback_accounting": accounting,
        "contributions": (accounting or {}).get("contributions", []) if accounting else [],
    }


@router.get("/recommendations/{run_id}/stops/{stop_code}/feedback")
@router.get("/recommendations/{run_id}/feedback/{stop_code}")
def read_group_audit(
    run_id: int = Path(gt=0),
    stop_code: Code = Path(),
    departure_at: AwareDatetime | None = Query(default=None),
    _user=Depends(allow()),
):
    with transaction() as conn:
        if departure_at is None:
            header = conn.execute(
                "SELECT departure_at FROM recommendation_runs WHERE id=%s", (run_id,)
            ).fetchone()
            if header is None:
                raise DomainError(404, "补给建议不存在")
            departure_at = header["departure_at"]
        return feedback.group_audit(conn, run_id, stop_code, departure_at)
