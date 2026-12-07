"""The API's standard error format, used by every endpoint.

Every error response is a JSON object with a single ``detail`` member:

- ``{"detail": "<message>"}`` for everything except validation failures.
  The HTTP status code says what kind of error it is.
- ``{"detail": [{"loc": [...], "type": "...", "msg": "..."}, ...]}`` for
  422 validation failures, with one entry per invalid field.

This module owns that format: the response models that document it in
OpenAPI, the reusable ``responses=`` fragments for routes, and the
exception handlers that guarantee it even for errors no route raised
itself (invalid input, unexpected exceptions).
"""

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ErrorResponse(BaseModel):
    """Any error other than a validation failure."""

    detail: str = Field(examples=["Task not found."])


class ValidationIssue(BaseModel):
    loc: list[str | int] = Field(
        description="Where the problem is, e.g. ['body', 'title'].",
        examples=[["body", "title"]],
    )
    type: str = Field(
        description="Machine-readable error type.", examples=["string_too_long"]
    )
    msg: str = Field(
        description="Human-readable explanation.",
        examples=["String should have at most 200 characters"],
    )


class ValidationErrorResponse(BaseModel):
    """A 422 response: one entry per invalid field. Input is never echoed."""

    detail: list[ValidationIssue]


Responses = dict[int | str, dict[str, Any]]

# Reusable fragments for a route's ``responses=`` argument, so the same
# errors are documented the same way everywhere.
UNAUTHORIZED: Responses = {
    status.HTTP_401_UNAUTHORIZED: {
        "model": ErrorResponse,
        "description": "Missing, invalid or expired access token.",
    }
}
VALIDATION_ERROR: Responses = {
    status.HTTP_422_UNPROCESSABLE_CONTENT: {
        "model": ValidationErrorResponse,
        "description": "The request was understood but a field is invalid.",
    }
}


def not_found(description: str) -> Responses:
    return {
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse, "description": description}
    }


async def _validation_error_handler(
    _request: Request, error: Exception
) -> JSONResponse:
    """Report validation errors without echoing the submitted values.

    FastAPI's default response includes each rejected input verbatim. For a
    login or registration body that would send a password back in the
    response, where it can end up in logs. Only the location, the error
    type and the message are returned.
    """
    assert isinstance(error, RequestValidationError)  # noqa: S101
    details = [
        {"loc": list(item["loc"]), "type": item["type"], "msg": item["msg"]}
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, content={"detail": details}
    )


async def _unexpected_error_handler(request: Request, error: Exception) -> JSONResponse:
    """Turn any unhandled exception into a generic 500 in the standard format.

    The details go to the server log only. Nothing about the failure (SQL,
    stack trace, file paths) is sent to the client.
    """
    logger.error(
        "Unhandled error on %s %s", request.method, request.url.path, exc_info=error
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error."},
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(Exception, _unexpected_error_handler)
