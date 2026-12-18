import re
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.domains.buildings.schemas import BuildingPlanInput


class WorkspaceInitializationRequest(BaseModel):
    tenant_name: str = Field(min_length=2, max_length=100)
    community_name: str = Field(min_length=2, max_length=100)

    @field_validator("tenant_name", "community_name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = re.sub(r"\s+", " ", value.strip())
        if len(normalized) < 2:
            raise ValueError("workspace names must contain at least two characters")
        return normalized


class WorkspaceBootstrapRequest(WorkspaceInitializationRequest):
    """First-run payload: workspace metadata and the first building in one request."""

    first_building: BuildingPlanInput


class WorkspaceInitializationData(BaseModel):
    tenant_id: UUID
    community_id: UUID
    group_id: UUID
    membership_id: UUID
    subscription_id: UUID
    trial_plan_code: str
    trial_starts_at: datetime
    trial_ends_at: datetime
    idempotency_replayed: bool


class WorkspaceBootstrapData(WorkspaceInitializationData):
    building_id: UUID
    building_name: str
    building_unit_count: int
    building_floor_count: int
    building_room_count: int
    building_special_floor_count: int
