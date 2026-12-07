from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, field_serializer

from app.core.config import settings


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    phone_number: str | None
    name: str
    email: str
    id: int
    created_at: datetime
    updated_at: datetime

    @field_serializer("created_at", "updated_at")
    def serialize_local_timestamp(self, value: datetime) -> datetime:
        # Treat legacy naive values as UTC; the migration preserves this convention.
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(settings.application_timezone)
