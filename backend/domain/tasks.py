from datetime import datetime

from core.errors import DomainError
from domain.recommendations import generate


def run(conn, kind, payload):
    if kind != "night-supply:plan":
        raise DomainError(400, "未知的补给推荐任务")
    departure = datetime.fromisoformat(payload["departure_at"])
    return generate(conn, payload["profile_code"], payload["route_code"], departure)
