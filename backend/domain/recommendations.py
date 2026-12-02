from core.errors import DomainError
from domain.feedback import category_boosts, list_feedback
from domain.profiles import profile_for
from domain.ranking import rank_stops
from domain.route_catalog import route_for
from domain.stops import list_stops


def generate(conn, profile_code, route_code, departure_at):
    profile = profile_for(conn, profile_code)
    route = route_for(conn, route_code)
    boosts = category_boosts(list_feedback(conn, profile_code), departure_at)
    candidates, eligible_count = rank_stops(profile, route, list_stops(conn), departure_at, boosts)
    run = conn.execute("""
        INSERT INTO recommendation_runs(profile_code,route_code,departure_at,max_detour_km,eligible_count)
        VALUES (%s,%s,%s,%s,%s) RETURNING id
    """, (profile_code, route_code, departure_at, profile["max_detour_km"], eligible_count)).fetchone()

    with conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO stop_suggestions(run_id,stop_code,rank,eta,detour_km,score,baseline,feedback_boost)
            VALUES (%(run_id)s,%(stop_code)s,%(rank)s,%(eta)s,%(detour_km)s,%(score)s,%(baseline)s,%(feedback_boost)s)
        """, [{"run_id": run["id"], "rank": rank, **row} for rank, row in enumerate(candidates, 1)])
    return {"run_id": run["id"], "eligible_count": eligible_count}


def read_run(conn, run_id):
    header = conn.execute("SELECT * FROM recommendation_runs WHERE id=%s", (run_id,)).fetchone()
    if header is None:
        raise DomainError(404, "补给建议不存在")
    suggestions = conn.execute("""
        SELECT pick.*, stop.label, stop.category, stop.status AS current_stop_status
        FROM stop_suggestions pick JOIN supply_stops stop ON stop.code=pick.stop_code
        WHERE pick.run_id=%s ORDER BY pick.rank
    """, (run_id,)).fetchall()
    return {"run": header, "suggestions": suggestions}
