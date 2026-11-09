"""Validated device request/response contracts; preserve legacy queued payloads."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, FiniteFloat, model_validator

Identifier = Annotated[str, Field(min_length=1, max_length=128)]


class AttendanceEvent(BaseModel):
    model_config = ConfigDict(strict=True, extra='allow')
    event_id: Identifier
    device_id: Identifier
    employee_id: Annotated[str, Field(max_length=128)]
    result: Literal['recognized', 'unknown'] = 'recognized'
    gallery_revision: Identifier
    source: Literal['edge', 'server']
    event_type: Literal['check_in', 'check_out'] | None = None
    similarity: Annotated[FiniteFloat, Field(ge=-1, le=1)]
    timestamp: Annotated[int, Field(ge=0, le=253402300799)] | None = None
    time_quality: Literal['system_clock', 'unsynced'] | None = None
    uptime_ms: Annotated[int, Field(ge=0)] | None = None


class EventAck(BaseModel):
    ack: str


class DetectionMetadata(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    detection_id: Annotated[str, Field(min_length=1, max_length=96, pattern=r'^[A-Za-z0-9_-]+$')]
    device_id: Annotated[str, Field(min_length=1, max_length=63, pattern=r'^[A-Za-z0-9_-]+$')]
    detected_at: AwareDatetime
    employee_id: Annotated[str, Field(min_length=1, max_length=63)] | None
    result: Literal['Recognized', 'Unknown']
    score_type: Literal['similarity']
    score: Annotated[FiniteFloat, Field(ge=-1, le=1)]
    gallery_revision: Annotated[str, Field(pattern=r'^[a-f0-9]{64}$')]

    @model_validator(mode='after')
    def identity_and_capture_time(self):
        if (self.result == 'Recognized') != (self.employee_id is not None):
            raise ValueError('Recognized requires an Employee ID; Unknown requires null')
        if self.detected_at > datetime.now(timezone.utc):
            raise ValueError('Capture time cannot be in the future')
        return self
