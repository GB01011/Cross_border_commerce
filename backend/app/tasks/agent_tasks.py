from __future__ import annotations

from app.core.celery_app import celery_app
from app.services.agent_workflow_service import agent_workflow_service


@celery_app.task(name="agent_workflow.execute")
def execute_agent_workflow(task_id: int) -> None:
    agent_workflow_service.execute_task(task_id)
