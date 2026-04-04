from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

from app.core.config import settings
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models.product import Product
from app.models.rag_workspace import RagMessage
from app.models.system import AgentWorkflowTask, AnalysisReport, AuditLog
from app.services.ai_service import ai_service
from app.services.mongo_store import mongo_store
from app.services.rag_service import rag_service


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AgentWorkflowService:
    def create_task(
        self,
        *,
        competitor_task_id: int,
        product_id: int,
        model_name: str | None,
        question: str | None,
        report_title: str | None,
        report_category: str,
        actor: str,
    ) -> AgentWorkflowTask:
        db = SessionLocal()
        try:
            selected_model = model_name or ai_service.get_selected_model()
            task = AgentWorkflowTask(
                competitor_task_id=competitor_task_id,
                product_id=product_id,
                model_name=selected_model,
                question=question,
                report_title=report_title,
                report_category=report_category,
                status="queued",
                progress=0,
                stage_logs=[],
                result_payload={"warnings": []},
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
            task = db.query(AgentWorkflowTask).filter(AgentWorkflowTask.id == task_id).first()
            if task:
                self._update_payload(task, queue_mode=queue_mode)
                self._append_log(task, "queue", f"dispatch={queue_mode}")
                db.commit()
        finally:
            db.close()

        db = SessionLocal()
        try:
            return db.query(AgentWorkflowTask).filter(AgentWorkflowTask.id == task_id).first()
        finally:
            db.close()

    def _enqueue_task(self, task_id: int) -> str:
        if settings.celery_enabled:
            try:
                from app.tasks.agent_tasks import execute_agent_workflow

                execute_agent_workflow.delay(task_id)
                return "celery"
            except Exception:
                pass
        threading.Thread(target=self.execute_task, args=(task_id,), daemon=True).start()
        return "thread"

    @staticmethod
    def _append_log(task: AgentWorkflowTask, stage: str, message: str) -> None:
        logs = list(task.stage_logs or [])
        logs.append({"ts": _now().isoformat(), "stage": stage, "message": message})
        task.stage_logs = logs

    @staticmethod
    def _append_warning(task: AgentWorkflowTask, message: str) -> None:
        payload = dict(task.result_payload or {})
        warnings = list(payload.get("warnings") or [])
        warnings.append(message)
        payload["warnings"] = warnings
        task.result_payload = payload

    @staticmethod
    def _update_payload(task: AgentWorkflowTask, **kwargs) -> None:
        payload = dict(task.result_payload or {})
        payload.update(kwargs)
        task.result_payload = payload

    def execute_task(self, task_id: int) -> None:
        db: Session = SessionLocal()
        try:
            task = db.query(AgentWorkflowTask).filter(AgentWorkflowTask.id == task_id).first()
            if not task:
                return

            task.status = "running"
            task.started_at = _now()
            task.progress = 5
            self._append_log(task, "started", "工作流任务启动")
            db.commit()

            state: dict[str, Any] = {
                "warnings": [],
                "competitor_text": "",
                "report_id": None,
                "rag_session_id": None,
                "source_message_id": None,
                "ai_result": None,
                "product_updated_fields": [],
            }

            def node_crawl(s: dict[str, Any]) -> dict[str, Any]:
                self._append_log(task, "crawl", "读取最新竞品抓取结果")
                items, total = mongo_store.list_snapshots(
                    task_id=task.competitor_task_id,
                    scope="latest",
                    page=1,
                    size=20,
                )
                if total <= 0:
                    raise RuntimeError("未找到竞品抓取结果，请先执行竞品任务")
                lines = []
                for idx, item in enumerate(items, start=1):
                    lines.append(
                        f"{idx}. title={item.get('title')} asin={item.get('asin')} "
                        f"price={item.get('price')} rating={item.get('rating')} url={item.get('source_url')}"
                    )
                s["competitor_text"] = "\n".join(lines)
                self._update_payload(task, competitor_items=total)
                task.progress = 20
                db.commit()
                return s

            def node_rag(s: dict[str, Any]) -> dict[str, Any]:
                try:
                    self._append_log(task, "rag", "创建RAG会话并注入竞品快照")
                    rag_session = rag_service.create_session(
                        db,
                        title=f"Agent任务-{task.id}",
                        scope_mode="all",
                        selected_model=task.model_name,
                    )
                    s["rag_session_id"] = rag_session.id
                    rag_service.ingest_file(
                        db,
                        session=rag_session,
                        file_name=f"competitor_task_{task.competitor_task_id}_latest.txt",
                        file_bytes=str(s.get("competitor_text") or "").encode("utf-8"),
                    )
                    question = task.question or "请基于竞品快照总结市场机会、差异化卖点、风险点与可执行建议。"
                    answer, citations, elapsed, trace = rag_service.answer_question(
                        db,
                        session=rag_session,
                        question=question,
                        analysis_mode=task.report_category,
                        template_id=None,
                        file_ids=None,
                        file_types=None,
                        quote_message_ids=None,
                    )
                    _ = citations, elapsed
                    msg = (
                        db.query(RagMessage)
                        .filter(RagMessage.session_id == rag_session.id, RagMessage.role == "assistant")
                        .order_by(RagMessage.id.desc())
                        .first()
                    )
                    if msg:
                        s["source_message_id"] = msg.id
                    report_title = (task.report_title or (answer or "分析报告")[:60]).strip()
                    report = AnalysisReport(
                        session_id=s["rag_session_id"],
                        source_message_id=s.get("source_message_id") or 0,
                        title=report_title,
                        category=task.report_category,
                        summary=answer or "",
                        structured_json=(trace or {}).get("structured_output") if trace else None,
                        created_by=task.created_by,
                    )
                    db.add(report)
                    db.flush()
                    s["report_id"] = report.id
                    self._append_log(task, "rag", "分析报告已生成并入库")
                except Exception as exc:
                    warn = f"RAG分析失败，降级继续: {exc}"
                    s["warnings"].append(warn)
                    self._append_warning(task, warn)
                    self._append_log(task, "rag", warn)

                task.progress = 55
                self._update_payload(
                    task,
                    rag_session_id=s.get("rag_session_id"),
                    source_message_id=s.get("source_message_id"),
                    report_id=s.get("report_id"),
                )
                db.commit()
                return s

            def node_ai(s: dict[str, Any]) -> dict[str, Any]:
                try:
                    product = db.query(Product).filter(Product.id == task.product_id, Product.deleted_at.is_(None)).first()
                    if not product:
                        raise RuntimeError("商品不存在或已删除")

                    self._append_log(task, "ai", "生成商品文案")
                    s["ai_result"] = ai_service.generate_sync(
                        product=product,
                        model_name=task.model_name,
                        language="zh-en",
                        length_mode="standard",
                        target_fields=[
                            "title_zh_opt",
                            "title_en",
                            "description",
                            "bullet_points",
                            "seo_keywords",
                        ],
                    )
                    self._append_log(task, "ai", "文案生成完成")
                except Exception as exc:
                    warn = f"AI文案失败，降级继续: {exc}"
                    s["warnings"].append(warn)
                    self._append_warning(task, warn)
                    self._append_log(task, "ai", warn)

                task.progress = 75
                self._update_payload(task, ai_result=s.get("ai_result"))
                db.commit()
                return s

            def node_persist(s: dict[str, Any]) -> dict[str, Any]:
                try:
                    product = db.query(Product).filter(Product.id == task.product_id, Product.deleted_at.is_(None)).first()
                    if not product:
                        raise RuntimeError("商品不存在，无法回填")
                    ai_result = s.get("ai_result") or {}
                    if ai_result.get("title_zh_opt"):
                        product.title_zh = ai_result.get("title_zh_opt")
                        s["product_updated_fields"].append("title_zh")
                    if ai_result.get("title_en"):
                        product.title_en = ai_result.get("title_en")
                        s["product_updated_fields"].append("title_en")
                    if ai_result.get("description"):
                        product.description = ai_result.get("description")
                        s["product_updated_fields"].append("description")
                    self._append_log(task, "persist", "产品字段回填完成")
                except Exception as exc:
                    warn = f"产品入库失败，降级继续: {exc}"
                    s["warnings"].append(warn)
                    self._append_warning(task, warn)
                    self._append_log(task, "persist", warn)
                return s

            langgraph_enabled = False
            try:
                from langgraph.graph import END, StateGraph

                workflow = StateGraph(dict)
                workflow.add_node("crawl", node_crawl)
                workflow.add_node("rag", node_rag)
                workflow.add_node("ai", node_ai)
                workflow.add_node("persist", node_persist)
                workflow.set_entry_point("crawl")
                workflow.add_edge("crawl", "rag")
                workflow.add_edge("rag", "ai")
                workflow.add_edge("ai", "persist")
                workflow.add_edge("persist", END)
                app = workflow.compile()
                state = app.invoke(state)
                langgraph_enabled = True
                self._append_log(task, "orchestrator", "LangGraph 编排执行完成")
            except Exception as exc:
                self._append_log(task, "orchestrator", f"LangGraph 不可用，降级线性执行: {exc}")
                state = node_persist(node_ai(node_rag(node_crawl(state))))

            db.add(
                AuditLog(
                    actor=task.created_by,
                    action="agent_workflow_execute",
                    target_type="agent_workflow_task",
                    target_id=str(task.id),
                    detail_json={
                        "report_id": state.get("report_id"),
                        "product_id": task.product_id,
                        "product_updated_fields": state.get("product_updated_fields") or [],
                        "warnings": state.get("warnings") or [],
                        "langgraph_enabled": langgraph_enabled,
                    },
                )
            )

            self._update_payload(task, product_updated_fields=state.get("product_updated_fields") or [], langgraph_enabled=langgraph_enabled)
            task.progress = 100
            task.ended_at = _now()
            task.error_message = None

            # 允许降级成功：只要报告或商品有任一落地即 success，否则 failed。
            if state.get("report_id") or (state.get("product_updated_fields") or []):
                task.status = "success"
                self._append_log(task, "done", "工作流执行完成")
            else:
                task.status = "failed"
                task.error_message = "所有关键落地步骤均失败，请检查 warnings"
                self._append_log(task, "done", "工作流结束，但未产出可落地结果")

            db.commit()
        except Exception as exc:
            task = db.query(AgentWorkflowTask).filter(AgentWorkflowTask.id == task_id).first()
            if task:
                task.status = "failed"
                task.error_message = str(exc)
                task.ended_at = _now()
                logs = list(task.stage_logs or [])
                logs.append({"ts": _now().isoformat(), "stage": "error", "message": str(exc)})
                task.stage_logs = logs
                db.commit()
        finally:
            db.close()


agent_workflow_service = AgentWorkflowService()
