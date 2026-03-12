from __future__ import annotations

import logging
import threading

import uvicorn

from src.api.server import create_app
from src.config import load_settings
from src.connectors.cisco_duo.client import DuoAuthFailureThresholdExceeded, DuoClient
from src.core.credential_validator import CredentialValidator, CredentialValidationError
from src.core.dedup import LruDeduper
from src.core.scheduler import IngestionScheduler
from src.core.shutdown_handler import ShutdownHandler
from src.core.state_manager import StateManager
from src.health import HealthState
from src.kafka.producer import KafkaProducerConfig, KafkaPublisher
from src.logging_config import configure_logging


logger = logging.getLogger(__name__)


def main() -> int:
    settings = load_settings()
    configure_logging(settings.log_level)

    shutdown = ShutdownHandler.create()
    shutdown.install_signal_handlers()

    health = HealthState()

    duo_client = DuoClient.from_settings(settings)
    kafka = KafkaPublisher(KafkaProducerConfig(bootstrap_servers=settings.kafka_bootstrap_servers))

    validator = CredentialValidator(duo_client=duo_client)
    try:
        validator.validate_startup_credentials()
        health.credentials_valid = True
    except CredentialValidationError as exc:
        logger.error("Credential validation failed", extra={"event": "credential_validation_failed"})
        return 1

    state_manager = StateManager(state_file_path=settings.state_file_path, lookback_hours=settings.lookback_hours)
    deduper = LruDeduper(max_size=10_000)

    scheduler = IngestionScheduler(interval_minutes=settings.ingestion_interval_minutes)

    def _wrap_job(job_id: str, fn):
        def _run():
            try:
                fn(deduper=deduper)
            except DuoAuthFailureThresholdExceeded:
                logger.error("Duo credentials unauthorized during runtime; initiating shutdown", extra={"event": "auth_threshold_exceeded", "data": {"job_id": job_id}})
                shutdown.initiate(exit_code=1)
            except Exception:
                logger.exception("Ingestion job failed", extra={"event": "job_failed", "data": {"job_id": job_id}})

        return _run

    from src.connectors.cisco_duo.ingestors.auth_logs import run_authentication_logs_job
    from src.connectors.cisco_duo.ingestors.activity_logs import run_activity_logs_job
    from src.connectors.cisco_duo.ingestors.admin_logs import run_administrator_logs_job

    scheduler.add_job(
        job_id="authentication_logs",
        func=_wrap_job(
            "authentication_logs",
            lambda deduper=None: run_authentication_logs_job(
                duo_client=duo_client,
                state_manager=state_manager,
                kafka=kafka,
            ),
        ),
    )
    scheduler.add_job(
        job_id="activity_logs",
        func=_wrap_job(
            "activity_logs",
            lambda deduper=None: run_activity_logs_job(
                duo_client=duo_client,
                state_manager=state_manager,
                kafka=kafka,
                deduper=deduper,
            ),
        ),
    )
    scheduler.add_job(
        job_id="administrator_logs",
        func=_wrap_job(
            "administrator_logs",
            lambda deduper=None: run_administrator_logs_job(
                duo_client=duo_client,
                state_manager=state_manager,
                kafka=kafka,
                deduper=deduper,
            ),
        ),
    )

    scheduler.start()
    health.scheduler_running = True

    app = create_app(settings=settings, health=health, duo_client=duo_client, kafka=kafka, shutdown=shutdown)

    server_config = uvicorn.Config(app, host=settings.api_host, port=settings.api_port, log_level="info")
    server = uvicorn.Server(server_config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    shutdown.wait()

    try:
        scheduler.shutdown(wait=True)
    except Exception:
        logger.exception("Scheduler shutdown failed", extra={"event": "scheduler_shutdown_failed"})

    kafka.flush(timeout_seconds=10)
    kafka.close()

    server.should_exit = True
    thread.join(timeout=10)

    return shutdown.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
