from __future__ import annotations

from app.core.celery_app import celery_app
from app.services.lora_service import lora_service


@celery_app.task(name="lora.train")
def execute_lora_train(task_id: int) -> None:
    lora_service.execute_train_task(task_id)
