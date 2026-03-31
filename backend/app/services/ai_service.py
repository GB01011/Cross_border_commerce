from __future__ import annotations

import json
import threading
from datetime import datetime, timezone

import requests

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.ai_generation import AIGenerationTask, AIModelConfig
from app.models.product import Product


def _now() -> datetime:
    return datetime.now(timezone.utc)


class AIService:
    def list_models(self) -> list[str]:
        try:
            resp = requests.get(f"{settings.ollama_base_url}/api/tags", timeout=8)
            resp.raise_for_status()
            data = resp.json()
            return [item.get("name") for item in data.get("models", []) if item.get("name")]
        except Exception:
            return [settings.ollama_default_model]

    def get_selected_model(self) -> str:
        db = SessionLocal()
        try:
            config = db.query(AIModelConfig).filter(AIModelConfig.id == 1).first()
            if not config:
                config = AIModelConfig(id=1, selected_model=settings.ollama_default_model)
                db.add(config)
                db.commit()
                db.refresh(config)
            return config.selected_model
        finally:
            db.close()

    def set_selected_model(self, model_name: str) -> str:
        db = SessionLocal()
        try:
            config = db.query(AIModelConfig).filter(AIModelConfig.id == 1).first()
            if not config:
                config = AIModelConfig(id=1, selected_model=model_name)
                db.add(config)
            else:
                config.selected_model = model_name
            db.commit()
            return model_name
        finally:
            db.close()

    def generate_sync(
        self,
        product: Product,
        model_name: str,
        language: str,
        length_mode: str,
        target_fields: list[str],
    ) -> dict:
        prompt = self._build_prompt(product, language, length_mode, target_fields)
        content = self._call_ollama(model_name, prompt)
        return self._parse_result(content, product, target_fields)

    def create_async_task(
        self,
        product_id: int,
        model_name: str,
        language: str,
        length_mode: str,
        target_fields: list[str],
    ) -> AIGenerationTask:
        db = SessionLocal()
        try:
            task = AIGenerationTask(
                product_id=product_id,
                model_name=model_name,
                language=language,
                length_mode=length_mode,
                target_fields=target_fields,
                status="queued",
                stage_logs=[],
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            task_id = task.id
        finally:
            db.close()

        threading.Thread(target=self._run_task, args=(task_id,), daemon=True).start()

        db = SessionLocal()
        try:
            return db.query(AIGenerationTask).filter(AIGenerationTask.id == task_id).first()
        finally:
            db.close()

    def _run_task(self, task_id: int) -> None:
        db = SessionLocal()
        try:
            task = db.query(AIGenerationTask).filter(AIGenerationTask.id == task_id).first()
            if not task:
                return

            product = db.query(Product).filter(Product.id == task.product_id, Product.deleted_at.is_(None)).first()
            if not product:
                task.status = "failed"
                task.error_message = "Product not found"
                task.ended_at = _now()
                db.commit()
                return

            task.status = "running"
            task.started_at = _now()
            task.stage_logs = [{"ts": _now().isoformat(), "stage": "started", "message": "任务启动"}]
            db.commit()

            self._append_log(task, "prompt", "正在构建提示词")
            prompt = self._build_prompt(product, task.language, task.length_mode, task.target_fields)

            self._append_log(task, "llm", f"调用模型 {task.model_name}")
            content = self._call_ollama(task.model_name, prompt)

            self._append_log(task, "parse", "解析模型结果")
            result = self._parse_result(content, product, task.target_fields)

            task.result_payload = result
            task.status = "success"
            task.ended_at = _now()
            self._append_log(task, "done", "生成完成")
            db.commit()
        except Exception as exc:
            task = db.query(AIGenerationTask).filter(AIGenerationTask.id == task_id).first()
            if task:
                task.status = "failed"
                task.error_message = str(exc)
                task.ended_at = _now()
                logs = task.stage_logs or []
                logs.append({"ts": _now().isoformat(), "stage": "error", "message": str(exc)})
                task.stage_logs = logs
                db.commit()
        finally:
            db.close()

    @staticmethod
    def _append_log(task: AIGenerationTask, stage: str, message: str) -> None:
        logs = list(task.stage_logs or [])
        logs.append({"ts": _now().isoformat(), "stage": stage, "message": message})
        task.stage_logs = logs

    @staticmethod
    def _build_prompt(product: Product, language: str, length_mode: str, target_fields: list[str]) -> str:
        length_rule = "简短版" if length_mode == "short" else "标准版"
        return (
            "你是跨境电商文案助手。请基于以下商品信息生成 JSON，不要输出 JSON 以外的文本。\n"
            f"语言范围: {language}。长度模式: {length_rule}。\n"
            f"目标字段: {target_fields}\n"
            f"SKU: {product.sku_code}\n"
            f"中文标题: {product.title_zh}\n"
            f"英文标题: {product.title_en or ''}\n"
            f"描述: {product.description or ''}\n"
            "JSON字段定义: title_zh_opt(string), title_en(string), bullet_points(array[5]), description(string), seo_keywords(array)"
        )

    @staticmethod
    def _call_ollama(model_name: str, prompt: str) -> str:
        resp = requests.post(
            f"{settings.ollama_base_url}/api/generate",
            json={"model": model_name, "prompt": prompt, "stream": False},
            timeout=settings.ai_task_timeout_seconds,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("response", "")

    @staticmethod
    def _parse_result(content: str, product: Product, target_fields: list[str]) -> dict:
        content = content.strip()
        result: dict
        try:
            start = content.find("{")
            end = content.rfind("}")
            if start >= 0 and end > start:
                result = json.loads(content[start : end + 1])
            else:
                raise ValueError("JSON not found")
        except Exception:
            result = {
                "title_zh_opt": product.title_zh,
                "title_en": product.title_en or product.title_zh,
                "bullet_points": ["卖点生成失败，请稍后重试"],
                "description": content[:1200] if content else (product.description or ""),
                "seo_keywords": [product.sku_code, product.title_zh],
            }

        normalized = {
            "title_zh_opt": result.get("title_zh_opt"),
            "title_en": result.get("title_en"),
            "bullet_points": result.get("bullet_points") or [],
            "description": result.get("description"),
            "seo_keywords": result.get("seo_keywords") or [],
        }
        return {key: normalized.get(key) for key in target_fields}


ai_service = AIService()
