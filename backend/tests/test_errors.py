"""Tests for the consistent error response format."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.core.errors import ConflictError, NotFoundError, register_error_handlers


class Payload(BaseModel):
    count: int


def build_app() -> FastAPI:
    test_app = FastAPI()
    register_error_handlers(test_app)

    @test_app.get("/missing")
    async def missing() -> None:
        raise NotFoundError("Ticket 42 does not exist.", code="ticket_not_found")

    @test_app.get("/conflict")
    async def conflict() -> None:
        raise ConflictError("Ticket is not waiting.", details={"status": "served"})

    @test_app.post("/validate")
    async def validate(payload: Payload) -> Payload:
        return payload

    @test_app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("unexpected")

    return test_app


@pytest.fixture
async def error_client() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=build_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


async def test_app_error_uses_its_status_and_code(error_client: AsyncClient) -> None:
    response = await error_client.get("/missing")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "ticket_not_found",
            "message": "Ticket 42 does not exist.",
            "details": None,
        }
    }


async def test_conflict_error_keeps_details(error_client: AsyncClient) -> None:
    response = await error_client.get("/conflict")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
    assert response.json()["error"]["details"] == {"status": "served"}


async def test_validation_error_format(error_client: AsyncClient) -> None:
    response = await error_client.post("/validate", json={"count": "not a number"})

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert body["details"][0]["loc"] == ["body", "count"]


async def test_unknown_route_returns_not_found_format(error_client: AsyncClient) -> None:
    response = await error_client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_unhandled_error_returns_500_without_leaking(error_client: AsyncClient) -> None:
    response = await error_client.get("/boom")

    assert response.status_code == 500
    assert response.json()["error"] == {
        "code": "internal_error",
        "message": "An unexpected error occurred.",
        "details": None,
    }
