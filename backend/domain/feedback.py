"""骑后反馈票与双领骑计票口径。

同一张建议单 (run_id) 的同一站 (stop_code) 上，每位领骑至多一票：

* 只有一票：该票直接生效，以其实到时间（缺省回退反馈时点）计衰减。
* 两票同向（同为 helpful 或同为 skipped）：合并为一票，取较早实到时间计龄，
  只产生一次加减分；较晚的票在核对视图里保留但不计贡献。
* 两票相反：冲突组暂不计分（pending_conflict），等待裁定。
* 裁定后：以获选票为准，用获选票的实到时间衰减，另一票不计分。
* 生效基准时间晚于本次出单出发时间：该组不计分。

排名在出单事务里读取已入账的票与裁定，结果（含核对快照）固化在建议单上；
之后的补报、裁定不改变已发排名。
"""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import math

from psycopg.types.json import Jsonb

from core.errors import DomainError

HALF_LIFE_DAYS = 14
EVENT_WEIGHT = {"helpful": 1.6, "skipped": -1.2}
CLAMP_MIN = -4.0
CLAMP_MAX = 4.0

VOTE_SELECT = """
    SELECT f.id, f.run_id, f.stop_code, f.rider_code, f.rider_user_id,
           f.verdict, f.observed_at, f.arrived_at, f.note, f.idempotency_key AS vote_key,
           stop.category,
           a.id AS adjudication_id, a.winning_vote_id, a.winner_rider_code,
           a.winner_verdict, a.idempotency_key AS adjudication_key,
           a.decided_by, a.created_at AS adjudicated_at
    FROM rider_feedback f
    JOIN supply_stops stop ON stop.code = f.stop_code
    LEFT JOIN feedback_adjudications a
        ON a.run_id = f.run_id AND a.stop_code = f.stop_code
"""


def arrival_basis(vote):
    """计衰减/比较出发所用的实到时间；旧数据没有 arrived_at 时回退 observed_at。"""
    return vote["arrived_at"] or vote["observed_at"]


def iso(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return value


def jsonable(value):
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, datetime):
        return iso(value)
    return value


def decay_for(basis_at, departure):
    """返回 (decay, age_days)；基准晚于出发时 decay 为 None。"""
    age_days = (departure - basis_at).total_seconds() / 86400.0
    if age_days < 0:
        return None, age_days
    return math.pow(2.0, -age_days / HALF_LIFE_DAYS), age_days


def _vote_line(vote, departure, counted, role):
    basis = arrival_basis(vote)
    decay, age_days = decay_for(basis, departure)
    weight = EVENT_WEIGHT[vote["verdict"]]
    contribution = None if decay is None else weight * decay
    return {
        "vote_id": vote["id"],
        "rider_code": vote["rider_code"],
        "rider_user_id": vote.get("rider_user_id"),
        "verdict": vote["verdict"],
        "observed_at": iso(vote["observed_at"]),
        "arrived_at": iso(vote.get("arrived_at")),
        "basis_at": iso(basis),
        "age_days": age_days,
        "decay": decay,
        "weight": weight,
        "contribution": contribution,
        "counted": counted,
        "role": role,
        "note": vote.get("note"),
    }


def build_accounting(votes, departure):
    """把一个档案的全部票解析成计分快照。

    返回的 boosts 是按类别合计并截在 [-4, 4] 的行为加分，供 ranking 使用；
    groups/contributions 是可核对的逐票明细（时间字段同时保留 datetime 与 ISO 形态
    由调用方决定：这里统一输出 JSON 安全的 ISO 字符串）。
    """
    grouped = defaultdict(list)
    for vote in votes:
        grouped[(vote["run_id"], vote["stop_code"])].append(vote)

    groups = []
    contributions = []
    category_totals = defaultdict(float)

    for (run_id, stop_code), members in grouped.items():
        members = sorted(members, key=lambda item: (arrival_basis(item), item["id"]))
        verdicts = {member["verdict"] for member in members}
        adjudication = next(
            (member for member in members if member.get("adjudication_id") is not None),
            None,
        )
        winner_id = adjudication["winning_vote_id"] if adjudication else None

        group = {
            "run_id": run_id,
            "stop_code": stop_code,
            "category": members[0]["category"],
            "vote_count": len(members),
            "status": "pending",
            "resolution": None,
            "effective_vote_id": None,
            "adjudication_id": adjudication["adjudication_id"] if adjudication else None,
            "winning_vote_id": winner_id,
            "basis_at": None,
            "age_days": None,
            "decay": None,
            "contribution": 0.0,
            "votes": [],
        }

        effective = None
        if adjudication is not None and winner_id is not None:
            effective = next((member for member in members if member["id"] == winner_id), None)
            if effective is not None:
                group["resolution"] = "adjudicated"
                group["status"] = "counted"
        elif len(verdicts) == 1:
            # 同向：一张票直接生效；多张同向票合并，以较早实到时间那张为代表。
            effective = members[0]
            group["resolution"] = "single" if len(members) == 1 else "merged_same"
            group["status"] = "counted"
        else:
            # 方向相反且尚无裁定：暂不计分。
            group["resolution"] = "pending_conflict"
            group["status"] = "pending"

        if effective is None and group["resolution"] == "pending_conflict":
            group["votes"] = [
                _vote_line(member, departure, False, "pending") for member in members
            ]
            groups.append(group)
            continue

        basis = arrival_basis(effective)
        decay, age_days = decay_for(basis, departure)
        if decay is None:
            # 生效票的到站（实到）时间晚于本次出发：不计分。
            group["status"] = "excluded"
            group["resolution"] = group["resolution"] or "arrival_after_departure"
            group["basis_at"] = iso(basis)
            group["age_days"] = age_days
            group["votes"] = [
                _vote_line(
                    member,
                    departure,
                    member["id"] == effective["id"],
                    "effective" if member["id"] == effective["id"] else "rejected",
                )
                for member in members
            ]
            groups.append(group)
            continue

        weight = EVENT_WEIGHT[effective["verdict"]]
        contribution = weight * decay
        group["effective_vote_id"] = effective["id"]
        group["basis_at"] = iso(basis)
        group["age_days"] = age_days
        group["decay"] = decay
        group["contribution"] = contribution

        for member in members:
            if member["id"] == effective["id"]:
                role = "effective"
                counted = True
            elif group["resolution"] == "merged_same":
                role = "merged"
                counted = False
            else:
                role = "rejected"
                counted = False
            group["votes"].append(_vote_line(member, departure, counted, role))

        category_totals[effective["category"]] += contribution
        contributions.append({
            "vote_id": effective["id"],
            "group_run_id": run_id,
            "run_id": run_id,
            "stop_code": stop_code,
            "category": effective["category"],
            "rider_code": effective["rider_code"],
            "verdict": effective["verdict"],
            "resolution": group["resolution"],
            "basis_at": iso(basis),
            "observed_at": iso(effective["observed_at"]),
            "arrived_at": iso(effective.get("arrived_at")),
            "age_days": age_days,
            "decay": decay,
            "weight": weight,
            "contribution": contribution,
        })
        groups.append(group)

    boosts = {
        category: max(CLAMP_MIN, min(CLAMP_MAX, total))
        for category, total in category_totals.items()
    }
    accounting = {
        "departure_at": iso(departure),
        "groups": groups,
        "scored_groups": [group for group in groups if group["status"] == "counted"],
        "excluded_groups": [group for group in groups if group["status"] != "counted"],
        "contributions": contributions,
        "category_totals": dict(category_totals),
        "boosts": boosts,
    }
    return accounting, boosts


def accounting_json(accounting):
    return Jsonb(jsonable(accounting))


def list_feedback(conn, profile_code):
    """档案下全部反馈票（含裁定信息），按时间与站点稳定排序。"""
    return conn.execute(
        f"""
        {VOTE_SELECT}
        JOIN recommendation_runs run ON run.id = f.run_id
        WHERE run.profile_code = %s
        ORDER BY f.observed_at DESC, f.run_id, f.stop_code, f.id
        """,
        (profile_code,),
    ).fetchall()


def load_profile_votes(conn, profile_code):
    return conn.execute(
        f"""
        {VOTE_SELECT}
        JOIN recommendation_runs run ON run.id = f.run_id
        WHERE run.profile_code = %s
        ORDER BY f.run_id, f.stop_code, f.id
        """,
        (profile_code,),
    ).fetchall()


def load_group(conn, run_id, stop_code):
    suggestion = conn.execute(
        "SELECT 1 FROM stop_suggestions WHERE run_id=%s AND stop_code=%s",
        (run_id, stop_code),
    ).fetchone()
    if suggestion is None:
        return None
    votes = conn.execute(
        f"{VOTE_SELECT} WHERE f.run_id=%s AND f.stop_code=%s ORDER BY f.id",
        (run_id, stop_code),
    ).fetchall()
    adjudication = conn.execute(
        "SELECT * FROM feedback_adjudications WHERE run_id=%s AND stop_code=%s",
        (run_id, stop_code),
    ).fetchone()
    return {"votes": votes, "adjudication": adjudication}


def category_boosts(events, departure):
    """旧的单票口径：每条记录各自按 observed_at 衰减。

    新的双领骑合并/裁定口径请使用 build_accounting；保留此函数以兼容既有调用与核对。
    """
    boosts = defaultdict(float)
    for event in events:
        if event["observed_at"] <= departure:
            age_days = (departure - event["observed_at"]).total_seconds() / 86400
            boosts[event["category"]] += EVENT_WEIGHT[event["verdict"]] * 2 ** (-age_days / HALF_LIFE_DAYS)
    return {category: max(-4.0, min(4.0, value)) for category, value in boosts.items()}


def record_feedback(conn, run_id, payload, rider_code, actor=None):
    candidate = conn.execute(
        "SELECT eta FROM stop_suggestions WHERE run_id=%s AND stop_code=%s",
        (run_id, payload.stop_code),
    ).fetchone()
    if candidate is None:
        raise DomainError(409, "只能记录当次建议内补给站的反馈")

    delay = payload.observed_at - candidate["eta"]
    if delay < timedelta() or delay > timedelta(days=7):
        raise DomainError(409, "反馈时间需落在预计抵达后七天内")

    arrived_at = payload.actual_arrival()
    # 以登录账号本人身份投票时回填用户外键；显式指定其它领骑称呼时不绑定账号。
    rider_user_id = actor["id"] if actor is not None and rider_code == actor["username"] else None

    if payload.idempotency_key:
        existing = conn.execute(
            "SELECT * FROM rider_feedback WHERE idempotency_key=%s",
            (payload.idempotency_key,),
        ).fetchone()
        if existing is not None:
            return existing

    posted = conn.execute("""
        INSERT INTO rider_feedback
            (run_id, stop_code, verdict, observed_at, note,
             rider_code, rider_user_id, arrived_at, idempotency_key)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT DO NOTHING RETURNING *
    """, (
        run_id,
        payload.stop_code,
        payload.verdict.value,
        payload.observed_at,
        payload.note,
        rider_code,
        rider_user_id,
        arrived_at,
        payload.idempotency_key,
    )).fetchone()
    if posted is None:
        raise DomainError(409, "这一领骑已记录本次建议中该站的反馈（每人一票）")
    return posted


def group_audit(conn, run_id, stop_code, departure):
    group_data = load_group(conn, run_id, stop_code)
    if group_data is None:
        raise DomainError(404, "补给建议或站点不存在")
    accounting, _boosts = build_accounting(group_data["votes"], departure)
    target = next(
        (group for group in accounting["groups"]
         if group["run_id"] == run_id and group["stop_code"] == stop_code),
        accounting["groups"][0] if accounting["groups"] else None,
    )
    return {"anchor_at": iso(departure), "group": target, "accounting": accounting}
