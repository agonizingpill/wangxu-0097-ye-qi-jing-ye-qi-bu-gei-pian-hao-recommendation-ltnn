from fastapi import APIRouter, Depends

from core.access import allow
from core.db import transaction
from domain import route_catalog, stops
from domain.contracts import Code, StopStatusInput

router = APIRouter(tags=["路线与补给时段"])


@router.get("/routes")
def list_routes(_=Depends(allow())):
    with transaction() as conn:
        return {"routes": route_catalog.list_routes(conn)}


@router.get("/routes/{code}")
def route_detail(code: Code, _=Depends(allow())):
    with transaction() as conn:
        return route_catalog.route_for(conn, code)


@router.get("/supply-stops")
def list_stops(_=Depends(allow())):
    with transaction() as conn:
        return {"stops": stops.list_stops(conn)}


@router.post("/supply-stops/{code}/status")
def availability(code: Code, body: StopStatusInput, _=Depends(allow("admin"))):
    with transaction() as conn:
        return stops.publish_status(conn, code, body.model_dump(mode="json"))
