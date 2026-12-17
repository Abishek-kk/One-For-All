"""Building blocks for request and response schemas."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints


class InputSchema(BaseModel):
    """Request bodies: unknown fields are rejected, surrounding whitespace is removed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ResponseSchema(BaseModel):
    """Responses, built from ORM objects with `Model.model_validate(orm_object)`."""

    model_config = ConfigDict(from_attributes=True)


def _required(max_length: int) -> StringConstraints:
    return StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)


# Required, non-blank strings, sized to their database columns.
Name100 = Annotated[str, _required(100)]
Name150 = Annotated[str, _required(150)]
Title = Annotated[str, _required(200)]
Label255 = Annotated[str, _required(255)]
LongText = Annotated[str, _required(10_000)]

# Department-specific category codes, e.g. PIPE_BURST or VALVE_REPLACEMENT.
CategoryCode = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z][A-Z0-9_]*$", max_length=64)
]
