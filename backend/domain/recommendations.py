from core.errors import DomainError
from domain import feedback
from domain.profiles import profile_for
from domain.ranking import rank_stops
from domain.route_catalog import route_for
from domain.stops import list_stops


def generate(conn, profile_code, route_code, departure_at):
    profile = profile_for(conn, profile_code)
    route = route_for(conn, route_code)

    # 出单事务内读取所有已入账的票与裁定；先提交的补报/裁定都会进入这份快照。
    votes = feedback.load_profile_votes(conn, profile_code)
    accounting, boosts = feedback.build_accounting(votes, departure_at)

    candidates, eligible_count = rank_stops(profile, route, list_stops(conn), departure_at, boosts)
    run = conn.execute("""
        INSERT INTO recommendation_runs(
            profile_code, route_code, departure_at, max_detour_km,
            eligible_count, feedback_accounting
        )
        VALUES (%s,%s,%s,%s,%s,%s) RETURNING id
    """, (
        profile_code,
        route_code,
        departure_at,
        profile["max_detour_km"],
        eligible_count,
        feedback.accounting_json(accounting),
    )).fetchone()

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

    # 该建议单各站当前的全部票与裁定（补报/裁定后可在此核对原始票）；
    # 排名与 header.feedback_accounting 是出单时固化的快照，不随之改变。
    vote_rows = conn.execute(
        """
        SELECT f.*, a.id AS adjudication_id, a.winning_vote_id,
               a.winner_rider_code, a.winner_verdict,
               a.idempotency_key AS adjudication_key, a.decided_by, a.created_at AS adjudicated_at
        FROM rider_feedback f
        LEFT JOIN feedback_adjudications a
            ON a.run_id=f.run_id AND a.stop_code=f.stop_code
        WHERE f.run_id=%s
        ORDER BY f.stop_code, f.id
        """,
        (run_id,),
    ).fetchall()
    votes_by_stop = {}
    for row in vote_rows:
        votes_by_stop.setdefault(row["stop_code"], []).append(row)
    for suggestion in suggestions:
        suggestion["votes"] = votes_by_stop.get(suggestion["stop_code"], [])

    accounting = header.get("feedback_accounting")
    return {
        "run": header,
        "suggestions": suggestions,
        # 出单时的计分票核对快照：每组的合并/裁定方式与每张票的贡献。
        "scoring": accounting,
        "feedback_accounting": accounting,
        "contributions": accounting.get("contributions", []) if isinstance(accounting, dict) else [],
    }
