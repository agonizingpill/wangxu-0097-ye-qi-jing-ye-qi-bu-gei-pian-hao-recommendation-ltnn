"""相反票的裁定。

每个 (run_id, stop_code) 冲突组至多一条裁定（数据库唯一约束）。
重试同一裁定（相同获选票，无论是否带幂等键）返回原裁定，不产生第二次加减分；
并发的首个裁定由唯一约束裁决，落败方重读已入账裁定并按同一结果回放。
"""

from psycopg.errors import UniqueViolation

from core.errors import DomainError
from domain import feedback


def _select_winner_id(payload, votes):
    selector = payload.winner_selector()
    if selector is None:
        raise DomainError(400, "裁定需要指定获选票：winner_vote_id、winner_rider_code 或 winner")
    kind, value = selector

    if kind == "vote":
        winner_id = int(value)
        if any(vote["id"] == winner_id for vote in votes):
            return winner_id
        raise DomainError(400, "获选票不属于该建议单的这一站")

    if kind == "rider":
        matches = [vote for vote in votes if vote["rider_code"] == value]
        if not matches:
            raise DomainError(400, f"领骑 {value} 没有在该站投票")
        return matches[0]["id"]

    # verdict：相反票组里每个方向恰有一票。
    matches = [vote for vote in votes if vote["verdict"] == value]
    if len(matches) != 1:
        raise DomainError(400, "按好评/跳过方向无法唯一确定获选票，请指定领骑或选票")
    return matches[0]["id"]


def _public_adjudication(row):
    return dict(row) if row is not None else None


def adjudicate(conn, run_id, stop_code, payload, actor=None):
    group_data = feedback.load_group(conn, run_id, stop_code)
    if group_data is None:
        raise DomainError(404, "补给建议或站点不存在")
    votes = group_data["votes"]
    existing = group_data["adjudication"]
    winner_id = _select_winner_id(payload, votes)

    def replay(adjudication, replayed=True):
        winner = next((vote for vote in votes if vote["id"] == adjudication["winning_vote_id"]), None)
        return {
            "adjudication": _public_adjudication(adjudication),
            "group": {
                "run_id": run_id,
                "stop_code": stop_code,
                "status": "adjudicated",
                "resolution": "adjudicated",
                "effective_vote_id": adjudication["winning_vote_id"],
                "winner_rider_code": adjudication["winner_rider_code"],
                "winner_verdict": adjudication["winner_verdict"],
                "votes": [dict(vote) for vote in votes],
                "winner": dict(winner) if winner is not None else None,
            },
            "replayed": replayed,
        }

    # 已裁定：同一获选票视为重试，幂等回放；不同裁定拒绝（不允许改写已入账裁定）。
    if existing is not None:
        if existing["winning_vote_id"] == winner_id:
            return replay(existing)
        raise DomainError(409, "该站的相反票已裁定；重试同一裁定不会重复计分，改判请联系管理员")

    # 幂等键命中其它请求也按回放/冲突处理。
    if payload.idempotency_key:
        keyed = conn.execute(
            "SELECT * FROM feedback_adjudications WHERE idempotency_key=%s",
            (payload.idempotency_key,),
        ).fetchone()
        if keyed is not None:
            if keyed["run_id"] == run_id and keyed["stop_code"] == stop_code \
                    and keyed["winning_vote_id"] == winner_id:
                return replay(keyed)
            raise DomainError(409, "该幂等键已用于另一项裁定")

    # 只有方向相反的两张票才进入裁定流程；同向票已自动合并计一票。
    verdicts = {vote["verdict"] for vote in votes}
    if len(verdicts) < 2:
        raise DomainError(409, "该站没有方向相反的两张票：同向票已按较早实到时间合并计一票")

    winner = next(vote for vote in votes if vote["id"] == winner_id)
    decided_by = actor["username"] if actor is not None else None

    try:
        # 保存点包住插入：并发唯一冲突时回滚到保存点，外层事务仍可重读已提交裁定。
        with conn.transaction():
            adjudication = conn.execute("""
                INSERT INTO feedback_adjudications
                    (run_id, stop_code, winning_vote_id, winner_rider_code,
                     winner_verdict, idempotency_key, decided_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                RETURNING *
            """, (
                run_id,
                stop_code,
                winner_id,
                winner["rider_code"],
                winner["verdict"],
                payload.idempotency_key,
                decided_by,
            )).fetchone()
    except UniqueViolation:
        current = conn.execute(
            "SELECT * FROM feedback_adjudications WHERE run_id=%s AND stop_code=%s",
            (run_id, stop_code),
        ).fetchone()
        if current is None and payload.idempotency_key:
            current = conn.execute(
                "SELECT * FROM feedback_adjudications WHERE idempotency_key=%s",
                (payload.idempotency_key,),
            ).fetchone()
        if current is not None and current["winning_vote_id"] == winner_id:
            return replay(current)
        if current is not None:
            raise DomainError(409, "该站的相反票已被并发裁定，请核对获选票后重试同一裁定") from None
        raise

    return replay(adjudication, replayed=False)
