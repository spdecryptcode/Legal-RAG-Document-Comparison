"""Celery application configuration.

Configures Celery with Redis as broker and result backend.
Separate queues for CPU-bound and GPU-bound tasks.
"""

from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "legal_rag",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    # Serialization
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",

    # Timezone
    timezone="UTC",
    enable_utc=True,

    # Task behaviour
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,  # Fair scheduling

    # Result expiration (24 hours)
    result_expires=86400,

    # Task routing — separate queues for different workloads
    task_routes={
        "app.workers.tasks.process_contract_task": {"queue": "ingestion"},
        "app.workers.tasks.compare_contracts_task": {"queue": "analysis"},
        "app.workers.tasks.generate_redline_task": {"queue": "analysis"},
    },

    # Default queue
    task_default_queue="default",

    # Concurrency settings (overridable at worker start)
    worker_concurrency=4,

    # Retry policy
    task_default_retry_delay=30,
    task_max_retries=3,

    # Broker connection
    broker_connection_retry_on_startup=True,
)

# Auto-discover tasks
celery_app.autodiscover_tasks(["app.workers"])
