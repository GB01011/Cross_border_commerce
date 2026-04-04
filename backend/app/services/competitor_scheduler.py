from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.competitor_task import CompetitorTask, CompetitorTaskRun
from app.services.amazon_adapter import amazon_adapter
from app.services.mongo_store import mongo_store
from app.services.scrapy_adapter import scrapy_adapter


class CompetitorScheduler:
    def __init__(self) -> None:
        self._locks: dict[int, threading.Event] = {}
        self._threads: dict[int, threading.Thread] = {}

    def start(self, task_id: int) -> None:
        if task_id in self._threads and self._threads[task_id].is_alive():
            return

        stop_event = threading.Event()
        self._locks[task_id] = stop_event
        worker = threading.Thread(target=self._loop, args=(task_id, stop_event), daemon=True)
        self._threads[task_id] = worker
        worker.start()

    def stop(self, task_id: int) -> None:
        event = self._locks.get(task_id)
        if event:
            event.set()

    def run_once(self, task_id: int) -> None:
        self._execute_task(task_id)

    def _loop(self, task_id: int, stop_event: threading.Event) -> None:
        while not stop_event.is_set():
            self._execute_task(task_id)
            db = SessionLocal()
            try:
                task = db.query(CompetitorTask).filter(CompetitorTask.id == task_id).first()
                if task is None or not task.scheduler_enabled:
                    break
                task.next_run_at = datetime.now(timezone.utc) + timedelta(minutes=task.interval_minutes)
                db.commit()
                wait_seconds = task.interval_minutes * 60
            finally:
                db.close()

            for _ in range(wait_seconds):
                if stop_event.is_set():
                    break
                time.sleep(1)

        db = SessionLocal()
        try:
            task = db.query(CompetitorTask).filter(CompetitorTask.id == task_id).first()
            if task:
                task.is_running = False
                task.scheduler_enabled = False
                task.status = "stopped"
                task.stopped_at = datetime.now(timezone.utc)
                task.next_run_at = None
                db.commit()
        finally:
            db.close()

    def _execute_task(self, task_id: int) -> None:
        db: Session = SessionLocal()
        run: CompetitorTaskRun | None = None
        try:
            task = db.query(CompetitorTask).filter(CompetitorTask.id == task_id).first()
            if task is None:
                return

            task.is_running = True
            task.status = "running"
            task.last_run_at = datetime.now(timezone.utc)
            run = CompetitorTaskRun(
                task_id=task.id,
                status="running",
                input_snapshot={
                    "asin_inputs": task.asin_inputs or [],
                    "link_inputs": task.link_inputs or [],
                    "keyword_inputs": task.keyword_inputs or [],
                    "use_playwright": task.use_playwright,
                },
            )
            db.add(run)
            db.commit()
            db.refresh(run)

            engine = (task.crawl_engine or "adapter").lower()
            used_engine = engine
            fallback_reason = ""
            if engine == "scrapy":
                try:
                    items = scrapy_adapter.crawl(
                        asin_inputs=task.asin_inputs or [],
                        link_inputs=task.link_inputs or [],
                        keyword_inputs=task.keyword_inputs or [],
                        max_items=task.max_items,
                        retry_times=task.retry_times,
                    )
                except Exception as exc:
                    used_engine = "adapter"
                    fallback_reason = f"; scrapy fallback: {exc}"
                    items = amazon_adapter.crawl(
                        asin_inputs=task.asin_inputs or [],
                        link_inputs=task.link_inputs or [],
                        keyword_inputs=task.keyword_inputs or [],
                        max_items=task.max_items,
                        retry_times=task.retry_times,
                        use_playwright=task.use_playwright,
                    )
            else:
                items = amazon_adapter.crawl(
                    asin_inputs=task.asin_inputs or [],
                    link_inputs=task.link_inputs or [],
                    keyword_inputs=task.keyword_inputs or [],
                    max_items=task.max_items,
                    retry_times=task.retry_times,
                    use_playwright=task.use_playwright,
                )
            mongo_store.save_snapshots(task.id, run.id, task.platform, items)

            run.status = "success"
            run.total_count = len(items)
            run.success_count = len(items)
            run.failed_count = 0
            run.message = f"抓取成功(engine={used_engine}, count={len(items)}){fallback_reason}"
            run.ended_at = datetime.now(timezone.utc)

            task.status = "idle"
            db.commit()
        except Exception as exc:
            if run is not None:
                run.status = "failed"
                run.message = str(exc)
                run.ended_at = datetime.now(timezone.utc)
            task = db.query(CompetitorTask).filter(CompetitorTask.id == task_id).first()
            if task:
                task.status = "error"
            db.commit()
        finally:
            db.close()


competitor_scheduler = CompetitorScheduler()
