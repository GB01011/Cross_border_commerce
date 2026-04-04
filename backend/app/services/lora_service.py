from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.system import AuditLog, LoraModelProfile, LoraTrainTask


def _now() -> datetime:
    return datetime.now(timezone.utc)


class LoraService:
    @staticmethod
    def _append_log(task: LoraTrainTask, stage: str, message: str) -> None:
        logs = list(task.stage_logs or [])
        logs.append({"ts": _now().isoformat(), "stage": stage, "message": message})
        task.stage_logs = logs

    def create_train_task(
        self,
        *,
        profile_name: str,
        base_model: str,
        dataset_name: str,
        epochs: int,
        batch_size: int,
        learning_rate: float,
        actor: str,
    ) -> LoraTrainTask:
        db = SessionLocal()
        try:
            task = LoraTrainTask(
                profile_name=profile_name.strip(),
                base_model=base_model.strip(),
                dataset_name=dataset_name.strip(),
                epochs=epochs,
                batch_size=batch_size,
                learning_rate=learning_rate,
                status="queued",
                progress=0,
                stage_logs=[],
                result_payload={},
                created_by=actor,
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            task_id = task.id
        finally:
            db.close()

        queue_mode = self._enqueue_task(task_id)
        db = SessionLocal()
        try:
            queued_task = db.query(LoraTrainTask).filter(LoraTrainTask.id == task_id).first()
            if queued_task:
                queued_task.queue_mode = queue_mode
                self._append_log(queued_task, "queue", f"dispatch={queue_mode}")
                db.commit()
        finally:
            db.close()

        db = SessionLocal()
        try:
            return db.query(LoraTrainTask).filter(LoraTrainTask.id == task_id).first()
        finally:
            db.close()

    def _enqueue_task(self, task_id: int) -> str:
        if settings.celery_enabled:
            try:
                from app.tasks.lora_tasks import execute_lora_train

                execute_lora_train.delay(task_id)
                return "celery"
            except Exception:
                pass
        threading.Thread(target=self.execute_train_task, args=(task_id,), daemon=True).start()
        return "thread"

    def execute_train_task(self, task_id: int) -> None:
        db = SessionLocal()
        try:
            task = db.query(LoraTrainTask).filter(LoraTrainTask.id == task_id).first()
            if not task:
                return

            task.status = "running"
            task.started_at = _now()
            task.progress = 5
            self._append_log(task, "start", "LoRA训练任务启动")
            db.commit()

            # Minimal fine-tune loop simulation for batch 9.
            phases = [
                ("prepare", "准备训练数据与模板", 25),
                ("train", "执行LoRA微调", 70),
                ("evaluate", "评估训练质量", 90),
                ("package", "封装适配器产物", 100),
            ]
            for stage, message, progress in phases:
                self._append_log(task, stage, message)
                task.progress = progress
                db.commit()
                time.sleep(0.3)

            adapter_path = f"./artifacts/lora/{task.profile_name}/adapter.bin"
            metrics = {
                "train_loss": round(1.2 / max(task.epochs, 1), 4),
                "eval_loss": round(1.0 / max(task.epochs, 1), 4),
                "style_score": 0.84,
            }

            profile = db.query(LoraModelProfile).filter(LoraModelProfile.profile_name == task.profile_name).first()
            if profile is None:
                profile = LoraModelProfile(
                    profile_name=task.profile_name,
                    base_model=task.base_model,
                    dataset_name=task.dataset_name,
                    status="ready",
                    adapter_path=adapter_path,
                    metrics_json=metrics,
                    created_by=task.created_by,
                )
                db.add(profile)
                db.flush()
            else:
                profile.base_model = task.base_model
                profile.dataset_name = task.dataset_name
                profile.status = "ready"
                profile.adapter_path = adapter_path
                profile.metrics_json = metrics

            task.status = "success"
            task.progress = 100
            task.ended_at = _now()
            task.error_message = None
            task.result_payload = {
                "profile_id": profile.id,
                "profile_name": profile.profile_name,
                "adapter_path": adapter_path,
                "metrics": metrics,
                "note": "第9批最小微调闭环：当前为模拟训练流程，可替换为真实LoRA脚本",
            }
            self._append_log(task, "done", "训练完成并生成适配器配置")

            db.add(
                AuditLog(
                    actor=task.created_by,
                    action="lora_train_execute",
                    target_type="lora_train_task",
                    target_id=str(task.id),
                    detail_json={
                        "profile_name": task.profile_name,
                        "base_model": task.base_model,
                        "dataset_name": task.dataset_name,
                        "queue_mode": task.queue_mode,
                    },
                )
            )
            db.commit()
        except Exception as exc:
            task = db.query(LoraTrainTask).filter(LoraTrainTask.id == task_id).first()
            if task:
                task.status = "failed"
                task.error_message = str(exc)
                task.ended_at = _now()
                self._append_log(task, "error", str(exc))
                db.commit()
        finally:
            db.close()


lora_service = LoraService()
