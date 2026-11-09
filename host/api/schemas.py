"""Validated device request/response contracts; preserve legacy queued payloads."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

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
