"""Shared error response models used in the OpenAPI documentation."""

from typing import Any

from pydantic import BaseModel


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


# Type of the `responses=` argument used to document error responses on routes.
ResponsesDoc = dict[int | str, dict[str, Any]]
