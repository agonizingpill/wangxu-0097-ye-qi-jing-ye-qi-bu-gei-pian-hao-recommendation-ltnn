from collections import defaultdict
from datetime import timedelta

from core.errors import DomainError

HALF_LIFE_DAYS = 14
EVENT_WEIGHT = {"helpful": 1.6, "skipped": -1.2}


def list_feedback(conn, profile_code):
    return conn.execute("""
        SELECT feedback.*, stop.category
        FROM rider_feedback feedback
        JOIN recommendation_runs run ON run.id=feedback.run_id
        JOIN supply_stops stop ON stop.code=feedback.stop_code
        WHERE run.profile_code=%s
        ORDER BY feedback.observed_at DESC, feedback.run_id, feedback.stop_code
    """, (profile_code,)).fetchall()


def category_boosts(events, departure):
    boosts = defaultdict(float)
    for event in events:
        if event["observed_at"] <= departure:
            age_days = (departure - event["observed_at"]).total_seconds() / 86400
            boosts[event["category"]] += EVENT_WEIGHT[event["verdict"]] * 2 ** (-age_days / HALF_LIFE_DAYS)
    return {category: max(-4., min(4., value)) for category, value in boosts.items()}


def record_feedback(conn, run_id, payload):
    candidate = conn.execute("""
        SELECT eta FROM stop_suggestions WHERE run_id=%s AND stop_code=%s
    """, (run_id, payload.stop_code)).fetchone()
    if candidate is None:
        raise DomainError(409, "只能记录当次建议内补给站的反馈")
    delay = payload.observed_at - candidate["eta"]
    if delay < timedelta() or delay > timedelta(days=7):
        raise DomainError(409, "反馈时间需落在预计抵达后七天内")
    posted = conn.execute("""
        INSERT INTO rider_feedback(run_id,stop_code,verdict,observed_at,note)
        VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING RETURNING *
    """, (run_id, payload.stop_code, payload.verdict.value, payload.observed_at, payload.note)).fetchone()
    if posted is None:
        raise DomainError(409, "这一站已记录本次骑行反馈")
    return posted
