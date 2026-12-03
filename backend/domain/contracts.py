from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{1,31}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
Weight = Annotated[int, Field(ge=0, le=10)]
# 领骑身份是业务称呼（可能是 LEAD-1、lead-a 或登录用户名），不套用路线点编码的大写规则。
RiderCode = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
IdempotencyKey = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class StopStatus(StrEnum):
    OPEN = "open_listed"
    SUSPENDED = "suspended"


class Verdict(StrEnum):
    HELPFUL = "helpful"
    SKIPPED = "skipped"


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProfileInput(Input):
    label: Text
    water_weight: Weight
    repair_weight: Weight
    food_weight: Weight
    max_detour_km: Annotated[float, Field(gt=0, le=20)]


class RecommendationInput(Input):
    profile_code: Code
    route_code: Code
    departure_at: AwareDatetime


class StopStatusInput(Input):
    status: StopStatus
    schedule_note: Text


class FeedbackInput(Input):
    stop_code: Code
    verdict: Verdict
    # 反馈/观察时点：原有口径，且需落在预计抵达后七天内。
    observed_at: AwareDatetime
    note: Text
    # 补报的领骑身份；缺省时取登录账号，保证每个账号对同一站只有一票。
    rider_code: RiderCode | None = None
    rider: RiderCode | None = None
    rider_name: RiderCode | None = None
    reporter: RiderCode | None = None
    leader: RiderCode | None = None
    leader_code: RiderCode | None = None
    # 实到时间：同向合并取较早者、裁定后取获选票，并以此计衰减；缺省回退 observed_at。
    arrived_at: AwareDatetime | None = None
    actual_arrived_at: AwareDatetime | None = None
    arrival_at: AwareDatetime | None = None
    actual_arrival_at: AwareDatetime | None = None
    idempotency_key: IdempotencyKey | None = None

    def rider_identity(self, actor: str | None, header_rider: str | None = None) -> str:
        for value in (
            self.rider_code,
            self.rider,
            self.rider_name,
            self.reporter,
            self.leader,
            self.leader_code,
            header_rider,
            actor,
        ):
            if value is not None and str(value).strip():
                return str(value).strip()
        return "lead"

    def actual_arrival(self):
        for value in (
            self.arrived_at,
            self.actual_arrived_at,
            self.arrival_at,
            self.actual_arrival_at,
        ):
            if value is not None:
                return value
        return self.observed_at


class AdjudicationInput(Input):
    # 集合式入口 POST /adjudications 在体里给出 run_id；路径式入口忽略它。
    run_id: int | None = Field(default=None, gt=0)
    # 路径里已带 run_id/stop_code 时可省略；走集合式路径时在体里给出。
    stop_code: Code | None = None
    # 三种指定获选票的方式，任一即可；按代码里最常见的命名同时接受别名。
    winner_vote_id: int | None = Field(default=None, gt=0)
    winning_vote_id: int | None = Field(default=None, gt=0)
    vote_id: int | None = Field(default=None, gt=0)
    winner_id: int | None = Field(default=None, gt=0)
    winner_rider_code: RiderCode | None = None
    winner_rider: RiderCode | None = None
    winner: Verdict | None = None
    decision: Verdict | None = None
    choice: RiderCode | int | None = None
    idempotency_key: IdempotencyKey | None = None
    note: Text | None = None

    def winner_selector(self):
        """返回 (kind, value)：vote / rider / verdict。"""
        for value in (self.winner_vote_id, self.winning_vote_id, self.vote_id, self.winner_id):
            if value is not None:
                return "vote", value
        for value in (self.winner_rider_code, self.winner_rider):
            if value is not None and str(value).strip():
                return "rider", str(value).strip()
        if self.winner is not None:
            return "verdict", self.winner.value
        if self.decision is not None:
            return "verdict", self.decision.value
        if self.choice is not None:
            text = str(self.choice).strip()
            if text.isdigit():
                return "vote", int(text)
            if text in (Verdict.HELPFUL.value, Verdict.SKIPPED.value):
                return "verdict", text
            return "rider", text
        return None
