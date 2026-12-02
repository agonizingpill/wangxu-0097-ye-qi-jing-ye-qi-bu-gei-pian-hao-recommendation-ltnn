from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints

Code = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9-]{1,31}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=160)]
Weight = Annotated[int, Field(ge=0, le=10)]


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
    observed_at: AwareDatetime
    note: Text
