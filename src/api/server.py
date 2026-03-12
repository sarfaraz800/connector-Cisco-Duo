from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from src.api.routes import router as api_router
from src.config import Settings
from src.core.shutdown_handler import ShutdownHandler
from src.health import HealthState
from src.kafka.producer import KafkaPublisher
from src.connectors.cisco_duo.client import DuoClient


def create_app(
    *,
    settings: Settings,
    health: HealthState,
    duo_client: DuoClient,
    kafka: KafkaPublisher,
    shutdown: ShutdownHandler,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield

    app = FastAPI(lifespan=lifespan)
    app.state.settings = settings
    app.state.health = health
    app.state.duo_client = duo_client
    app.state.kafka = kafka
    app.state.shutdown = shutdown
    app.include_router(api_router)
    return app
