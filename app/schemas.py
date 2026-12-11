from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

KEY_PATTERN = r"^[a-z0-9_-]+$"

class Rule(BaseModel):
    attribute: str = Field(min_length=1, max_length=100)
    operator: Literal["equals","in"]
    value: str | bool | list[str]

    @model_validator(mode="after")
    def check_value_matches_operator(self)->"Rule":
        if self.operator == "in" and not isinstance(self.value, list):
            raise ValueError("operator 'in' needs a list value")
        if self.operator == "equals" and isinstance(self.value, str):
            raise ValueError("operator 'equals' needs a single value, not a list")
        return self

class FlagBase(BaseModel):
    description: str | None = Field(default=None, max_length=500)
    enabled: bool = False
    rollout_percentage: int = Field(default=100, ge=0, le=100)
    rules: list[Rule] = Field(default_factory=list)


class FlagCreate(BaseModel):
    key: str = Field(min_length=1, max_length=100, pattern=KEY_PATTERN)

class FlagUpdate(BaseModel):
    """Every field is optional, Patch sends only what changes."""

    description: str | None = Field(default=None, max_length=500)
    enabled: bool | None = None
    rollout_percentage: int | None = Field(default=None, ge=0, le=100)
    rules: list[Rule] | None = None

    @model_validator(mode="after")
    def reject_null_for_required_fields(self)-> "FlagUpdate":
        for name in ("enabled", "rollout_percentage", "rules"):
            if name in self.model_fields_set and getattr(self, name) is not None:
                raise ValueError(f"{name} cannot be null")
        return self

class FlagRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id:int
    key: str
    created_at: datetime
    updated_at: datetime

class EvaluateRequest(BaseModel):
    flag_key: str
    user_id: str = Field(min_length=1)
    attributes: dict[str,str |bool |int|float] = Field(default_factory=dict)

class EvaluateResponse(BaseModel):
    flag_key: str
    enabled: bool
    reason: Literal["disabled", "targeting_mismatch", "rollout","rollout_excluded"]