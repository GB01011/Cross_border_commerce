from __future__ import annotations

import json
import threading
from collections.abc import Callable
from datetime import datetime, timezone
from time import perf_counter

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
        result, _ = self._generate_with_validation_retry(
            product=product,
            model_name=model_name,
            language=language,
            length_mode=length_mode,
            target_fields=target_fields,
        )
        return result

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
            result, trace = self._generate_with_validation_retry(
                product=product,
                model_name=task.model_name,
                language=task.language,
                length_mode=task.length_mode,
                target_fields=task.target_fields,
                log_cb=lambda stage, message: self._append_log(task, stage, message),
            )
            self._append_log(
                task,
                "trace",
                f"attempts={trace.get('attempts')} final_provider={trace.get('final_provider')} elapsed_ms={trace.get('elapsed_ms')}",
            )
            if trace.get("validation_issues"):
                self._append_log(task, "trace", f"validation_issues={trace.get('validation_issues')}")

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
        contract = AIService._target_contract(target_fields)
        return (
            "你是跨境电商文案助手。请严格输出一个合法 JSON 对象，不要输出 JSON 以外的任何文本。\n"
            f"语言范围: {language}。长度模式: {length_rule}。\n"
            f"目标字段: {target_fields}\n"
            f"SKU: {product.sku_code}\n"
            f"中文标题: {product.title_zh}\n"
            f"英文标题: {product.title_en or ''}\n"
            f"描述: {product.description or ''}\n"
            f"输出约束: {contract['rules']}\n"
            f"JSON模板(仅示例键，不要增加额外键): {json.dumps(contract['schema'], ensure_ascii=False)}"
        )

    @staticmethod
    def _target_contract(target_fields: list[str]) -> dict:
        normalized_fields = [f for f in target_fields if f in {"title_zh_opt", "title_en", "bullet_points", "description", "seo_keywords"}]
        schema: dict = {}
        for field in normalized_fields:
            if field in {"title_zh_opt", "title_en", "description"}:
                schema[field] = ""
            else:
                schema[field] = []
        return {
            "schema": schema,
            "rules": "必须包含所有目标字段；title_zh_opt/title_en/description 为字符串；bullet_points 和 seo_keywords 为字符串数组；禁止返回 markdown 代码块。",
        }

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
    def _call_langchain(model_name: str, prompt: str) -> str:
        # Lazy import keeps backward compatibility when LangChain is not installed yet.
        from langchain_core.output_parsers import StrOutputParser
        from langchain_core.prompts import PromptTemplate
        from langchain_core.runnables import RunnableLambda

        template = PromptTemplate.from_template("{prompt_input}")

        def _invoke_ollama(prompt_value) -> str:
            to_text = getattr(prompt_value, "to_string", None)
            rendered = to_text() if callable(to_text) else str(prompt_value)
            return AIService._call_ollama(model_name, rendered)

        chain = template | RunnableLambda(_invoke_ollama) | StrOutputParser()
        return chain.invoke({"prompt_input": prompt})

    @staticmethod
    def _call_llm_with_fallback(
        model_name: str,
        prompt: str,
        log_cb: Callable[[str, str], None] | None = None,
    ) -> tuple[str, str, bool, list[str]]:
        preferred = (settings.ai_provider_preference or "langchain").strip().lower()
        if preferred not in {"langchain", "direct"}:
            preferred = "langchain"

        provider_order = [preferred, "direct" if preferred == "langchain" else "langchain"]
        errors: list[str] = []

        for idx, provider in enumerate(provider_order):
            try:
                if provider == "langchain":
                    if log_cb:
                        log_cb("provider", "尝试 LangChain 主链路")
                    content = AIService._call_langchain(model_name, prompt)
                else:
                    if log_cb:
                        log_cb("provider", "尝试 Direct 兜底链路")
                    content = AIService._call_ollama(model_name, prompt)
                return content, provider, idx > 0, errors
            except Exception as exc:
                errors.append(f"{provider}: {exc}")
                if log_cb:
                    log_cb("provider", f"{provider} 链路失败: {exc}")

        raise RuntimeError("; ".join(errors))

    @staticmethod
    def _parse_result_with_validation(content: str, product: Product, target_fields: list[str]) -> tuple[dict, list[str]]:
        issues: list[str] = []
        content = (content or "").strip()
        result: dict
        try:
            start = content.find("{")
            end = content.rfind("}")
            if start >= 0 and end > start:
                result = json.loads(content[start : end + 1])
            else:
                raise ValueError("JSON not found")
        except Exception as exc:
            issues.append(f"json_parse_failed: {exc}")
            result = {}

        normalized = {
            "title_zh_opt": result.get("title_zh_opt"),
            "title_en": result.get("title_en"),
            "bullet_points": result.get("bullet_points") if isinstance(result.get("bullet_points"), list) else [],
            "description": result.get("description"),
            "seo_keywords": result.get("seo_keywords") if isinstance(result.get("seo_keywords"), list) else [],
        }

        for field in target_fields:
            if field not in normalized:
                issues.append(f"missing_field:{field}")
                continue
            val = normalized.get(field)
            if field in {"title_zh_opt", "title_en", "description"} and val is not None and not isinstance(val, str):
                issues.append(f"invalid_type:{field}")
            if field in {"bullet_points", "seo_keywords"} and not isinstance(val, list):
                issues.append(f"invalid_type:{field}")

        # Quality defaults to keep API stable even when model output is partially malformed.
        if not normalized.get("title_zh_opt"):
            normalized["title_zh_opt"] = product.title_zh
        if not normalized.get("title_en"):
            normalized["title_en"] = product.title_en or product.title_zh
        if not normalized.get("description"):
            normalized["description"] = product.description or ""
        if not normalized.get("bullet_points"):
            normalized["bullet_points"] = ["卖点生成失败，请稍后重试"]
        if not normalized.get("seo_keywords"):
            normalized["seo_keywords"] = [product.sku_code, product.title_zh]

        return ({key: normalized.get(key) for key in target_fields}, issues)

    def _generate_with_validation_retry(
        self,
        *,
        product: Product,
        model_name: str,
        language: str,
        length_mode: str,
        target_fields: list[str],
        log_cb: Callable[[str, str], None] | None = None,
    ) -> tuple[dict, dict]:
        base_prompt = self._build_prompt(product, language, length_mode, target_fields)
        retries = max(settings.ai_generate_retry_count, 0)
        strict_json = bool(settings.ai_strict_json_output)
        attempts: list[dict] = []
        final_result: dict | None = None
        final_issues: list[str] = []
        start = perf_counter()

        prompt = base_prompt
        for attempt in range(1, retries + 2):
            if log_cb:
                log_cb("llm", f"第{attempt}次生成尝试")
            content, provider, fallback_used, provider_errors = self._call_llm_with_fallback(
                model_name,
                prompt,
                log_cb=log_cb,
            )
            parsed, issues = self._parse_result_with_validation(content, product, target_fields)
            attempt_trace = {
                "attempt": attempt,
                "provider": provider,
                "fallback_used": fallback_used,
                "provider_errors": provider_errors,
                "validation_issues": issues,
            }
            attempts.append(attempt_trace)
            final_result = parsed
            final_issues = issues

            if not strict_json or not issues:
                break

            if attempt <= retries:
                prompt = (
                    f"{base_prompt}\n\n"
                    f"上次输出存在问题: {issues}。"
                    "请仅返回合法 JSON，对所有目标字段补齐并满足类型约束。"
                )
                if log_cb:
                    log_cb("retry", f"校验未通过，准备第{attempt + 1}次重试")

        elapsed_ms = int((perf_counter() - start) * 1000)
        trace = {
            "attempts": len(attempts),
            "final_provider": attempts[-1]["provider"] if attempts else "unknown",
            "validation_issues": final_issues,
            "elapsed_ms": elapsed_ms,
        }
        return final_result or {}, trace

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
