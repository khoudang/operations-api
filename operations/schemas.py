from typing import Annotated, Literal, Generic, TypeVar
from pydantic import Field
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Key = Annotated[str, StringConstraints(pattern=r'^[A-Z0-9][A-Z0-9_-]{0,39}$')]
Location = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]

# SQLAlchemy Integer maps to signed 32-bit INTEGER on PostgreSQL.
ID_MAX = 2147483647
RecordId = Annotated[int, Field(ge=1, le=ID_MAX)]
ForeignId = Annotated[int, Field(ge=1, le=ID_MAX, strict=True)]

T = TypeVar('T')

class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int

class Error(BaseModel):
    detail: str

class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')

class AssetCreate(Input):
    asset_key: Key
    name: Name
    location: Location = ''

class PatchInput(Input):
    @model_validator(mode='after')
    def reject_null(self):
        if any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError('Explicit null is not allowed; omit unchanged fields')
        return self

class AssetPatch(PatchInput):
    asset_key: Key | None = None
    name: Name | None = None
    location: Location | None = None

Status = Literal['open', 'in_progress', 'done']
Priority = Literal['low', 'normal', 'high']
Notes = Annotated[str, StringConstraints(max_length=2000)]

class OrderCreate(Input):
    asset_id: ForeignId
    title: Name
    status: Status = 'open'
    priority: Priority = 'normal'
    notes: Notes = ''

class OrderPatch(PatchInput):
    asset_id: ForeignId | None = None
    title: Name | None = None
    status: Status | None = None
    priority: Priority | None = None
    notes: Notes | None = None

class OrderOut(OrderCreate):
    model_config = ConfigDict(from_attributes=True)
    id: RecordId

class AssetOut(AssetCreate):
    model_config = ConfigDict(from_attributes=True)
    id: RecordId
