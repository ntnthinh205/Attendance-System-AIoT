"""Validated device request/response contracts; preserve legacy queued payloads."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, FiniteFloat, model_validator
from pydantic_core import PydanticCustomError
from host.gallery.model import MODEL_PATTERN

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


EdgeID = Annotated[str, Field(min_length=1, max_length=63, pattern=r'^[A-Za-z0-9_-]+$')]
Secret = Annotated[str, Field(min_length=32, max_length=128, pattern=r'^[A-Za-z0-9_-]+$')]


class ManagerRequest(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    device_id: EdgeID
    session_token: Secret


class ManagerChallenge(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    device_id: EdgeID
    purpose: Literal['login', 'delete']
    session_token: Secret | None = None
    target_id: EdgeID | None = None
    target_version: Annotated[int, Field(ge=1, le=0xffffffff)] | None = None
    viewer_port: Annotated[int, Field(ge=1, le=65535)] | None = None

    @model_validator(mode='after')
    def deletion_target(self):
        if self.purpose == 'delete' and any(value is None for value in
                (self.session_token, self.target_id, self.target_version)):
            raise ValueError('Delete requires an active session and versioned target')
        if self.purpose == 'login' and any(value is not None for value in
                (self.session_token, self.target_id, self.target_version)):
            raise ValueError('Login cannot include a session or deletion target')
        return self


class ManagerAuthentication(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    device_id: EdgeID
    challenge: Secret
    employee_id: EdgeID
    employee_version: Annotated[int, Field(ge=1, le=0xffffffff)]
    template_version: Annotated[int, Field(ge=1, le=0xffffffff)]
    gallery_revision: Annotated[str, Field(pattern=r'^[a-f0-9]{64}$')]
    session_token: Secret | None = None


class ManagerPasswordAuthentication(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    device_id: EdgeID
    challenge: Secret
    username: Annotated[str, Field(min_length=1, max_length=150)]
    password: Annotated[str, Field(min_length=1, max_length=128)]


class ManagerPasswordRedeem(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')
    device_id: EdgeID
    grant: Secret
    session_token: Secret | None = None


class EmployeeChange(ManagerRequest):
    operation_id: Annotated[str, Field(min_length=1, max_length=96, pattern=r'^[A-Za-z0-9_-]+$')]
    action: Literal['create', 'update', 'delete']
    employee_id: EdgeID
    expected_version: Annotated[int, Field(ge=0, le=0xfffffffe)]
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    role: Literal['employee'] | None = None
    model: Annotated[str, Field(pattern=MODEL_PATTERN)] | None = None
    embedding: Annotated[list[FiniteFloat], Field(min_length=512, max_length=512)] | None = None
    username: Annotated[str, Field(min_length=1, max_length=150, pattern=r'^[A-Za-z0-9@.+_-]+$')] | None = None
    password: Annotated[str, Field(min_length=10, max_length=128)] | None = None
    confirmed: bool = False
    delete_proof: Secret | None = None

    @model_validator(mode='after')
    def operation_fields(self):
        if self.action == 'delete':
            if not self.confirmed or self.expected_version == 0:
                raise ValueError('Delete requires confirmation and an employee version')
            if any(value is not None for value in (self.name, self.role, self.model, self.embedding,
                                                   self.username, self.password)):
                raise ValueError('Delete cannot change employee fields')
        else:
            if self.name is None or self.role is None:
                raise ValueError('Create/update requires name and role')
            if (self.model is None) != (self.embedding is None) or (self.action == 'create' and self.embedding is None):
                raise ValueError('Face enrollment requires both a model and a newly captured template')
            if (len(self.name.encode('utf-8')) > 319 or self.name != self.name.strip() or
                    any(ord(c) < 32 or ord(c) == 127 for c in self.name)):
                raise PydanticCustomError('employee_name', 'Name must fit 319 UTF-8 bytes without surrounding whitespace or control characters')
            if self.embedding is not None and not .9 <= sum(value * value for value in self.embedding) <= 1.1:
                raise PydanticCustomError('employee_face', 'Face template must be normalized')
            if self.confirmed or self.delete_proof is not None:
                raise ValueError('Deletion proof is only valid for delete')
            if self.action == 'create':
                if self.expected_version != 0 or self.username is None or self.password is None:
                    raise ValueError('Create requires a new account and expected version zero')
                if self.password.isdigit() or self.username.casefold() in self.password.casefold():
                    raise PydanticCustomError('employee_password', 'Choose a password unrelated to the username, containing non-digits')
            elif self.expected_version == 0 or self.username is not None or self.password is not None:
                raise ValueError('Update requires an existing version; account passwords change through the personal page')
        return self
