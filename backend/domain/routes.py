from fastapi import APIRouter

from domain.planning_routes import router as planning
from domain.route_routes import router as catalog

router = APIRouter()
router.include_router(catalog)
router.include_router(planning)
