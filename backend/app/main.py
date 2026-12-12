"""FastAPI application entry point."""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import ws
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging, get_logger
from app.core.middleware import request_logging_middleware
from app.core.redis import redis_client
from app.db.session import SessionFactory, engine
from app.realtime import broker
from app.realtime.broker import RedisBroker, get_broker
from app.realtime.manager import manager
from app.schemas.errors import ErrorResponse
from app.services import push


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logger = get_logger(__name__)
    logger.info("startup", version=settings.app_version, env=settings.app_env)

    # Each worker subscribes once and forwards branch events to its own WebSockets.
    subscriber: asyncio.Task[None] | None = None
    current_broker = get_broker()
    if isinstance(current_broker, RedisBroker):
        subscriber = asyncio.create_task(current_broker.listen(manager.dispatch))

    # Web Push runs on the worker that made the change, so each alert is sent once.
    push_listener = None
    if settings.push_enabled:
        push_listener = push.make_listener(SessionFactory, push.WebPushSender(settings))
        broker.add_local_listener(push_listener)
    logger.info("web_push", enabled=settings.push_enabled)

    yield

    if push_listener is not None:
        broker.remove_local_listener(push_listener)
    await broker.drain_local_listeners()

    if subscriber is not None:
        subscriber.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await subscriber
    await redis_client.aclose()
    await engine.dispose()
    logger.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level, json_output=settings.app_env == "production")

    app = FastAPI(
        title="Dawri API",
        description="Virtual queue management: tickets, counters, real-time updates.",
        version=settings.app_version,
        lifespan=lifespan,
        responses={
            422: {"model": ErrorResponse, "description": "Validation error"},
            500: {"model": ErrorResponse, "description": "Unexpected error"},
        },
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(request_logging_middleware)

    register_error_handlers(app)
    app.include_router(api_router)
    app.include_router(ws.router)
    return app


app = create_app()
