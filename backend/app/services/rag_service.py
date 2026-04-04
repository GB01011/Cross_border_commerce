from __future__ import annotations

import json
import math
import re
import csv
import hashlib
import threading
from datetime import datetime, timezone
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any, Callable

import pandas as pd
import requests
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.product import Product
from app.models.rag_workspace import (
    AnalysisTemplate,
    ComplianceRule,
    RagEmbeddingCache,
    RagAskTask,
    RagChunk,
    RagFile,
    RagMessage,
    RagSession,
)
from app.services.object_storage import object_storage


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_title(text: str) -> str:
    raw = re.sub(r"\s+", " ", text).strip()
    return raw[:48] if raw else "未命名会话"


def _cosine_similarity(vec1: list[float], vec2: list[float]) -> float:
    if not vec1 or not vec2 or len(vec1) != len(vec2):
        return 0.0
    dot = sum(a * b for a, b in zip(vec1, vec2))
    norm1 = math.sqrt(sum(a * a for a in vec1))
    norm2 = math.sqrt(sum(b * b for b in vec2))
    if norm1 == 0 or norm2 == 0:
        return 0.0
    return dot / (norm1 * norm2)


def _tokenize_cn_en(text: str) -> set[str]:
    parts = re.findall(r"[\u4e00-\u9fff]|[a-zA-Z0-9_]+", text.lower())
    return {p for p in parts if p.strip()}


def _lexical_overlap_score(query: str, content: str) -> float:
    q = _tokenize_cn_en(query)
    c = _tokenize_cn_en(content)
    if not q or not c:
        return 0.0
    return len(q & c) / max(len(q), 1)


class RagService:
    DEFAULT_TEMPLATES = [
        {
            "name": "选品竞品洞察-标准模板",
            "category": "product_insight",
            "prompt_prefix": "请从市场机会、竞品差异、进入壁垒、风险点四部分输出，并给出优先级建议。",
            "output_schema": {
                "summary": "",
                "opportunities": [""],
                "competitor_gaps": [""],
                "risks": [""],
                "actions": [""],
            },
        },
        {
            "name": "销售广告优化-标准模板",
            "category": "sales_ads",
            "prompt_prefix": "请重点分析CTR、CVR、CPC、ACoS、ROI变化，并给出可执行优化动作与预期影响。",
            "output_schema": {
                "summary": "",
                "metrics": {
                    "ctr": "",
                    "cvr": "",
                    "cpc": "",
                    "acos": "",
                    "roi": "",
                },
                "issues": [""],
                "actions": [""],
            },
        },
        {
            "name": "Amazon合规筛查-标准模板",
            "category": "compliance",
            "prompt_prefix": "请输出高/中/低风险分级，并明确每项风险触发依据与建议整改项。",
            "output_schema": {
                "summary": "",
                "high_risk": [""],
                "medium_risk": [""],
                "low_risk": [""],
                "actions": [""],
            },
        },
        {
            "name": "利润核算增强-标准模板",
            "category": "profit",
            "prompt_prefix": "请输出利润结论、主要成本项、敏感因子和优化动作。",
            "output_schema": {
                "summary": "",
                "avg_net_profit": "",
                "avg_roi": "",
                "top_cost_items": [""],
                "actions": [""],
            },
        },
    ]

    DEFAULT_COMPLIANCE_RULES = [
        {
            "platform": "amazon",
            "region": "US",
            "rule_code": "AMZ-US-CPSIA",
            "rule_name": "儿童产品 CPSIA",
            "description": "儿童类产品需满足 CPSIA 测试与标签要求。",
            "keyword_hints": ["toy", "children", "kid", "婴儿", "儿童", "玩具"],
        },
        {
            "platform": "amazon",
            "region": "US",
            "rule_code": "AMZ-US-FCC",
            "rule_name": "电子产品 FCC",
            "description": "无线或电子设备通常需要 FCC 合规信息。",
            "keyword_hints": ["wireless", "bluetooth", "wifi", "charger", "电子", "无线"],
        },
        {
            "platform": "amazon",
            "region": "EU",
            "rule_code": "AMZ-EU-CE",
            "rule_name": "CE 标志",
            "description": "进入欧盟市场的相关品类需满足 CE 标志及技术文件要求。",
            "keyword_hints": ["ce", "欧盟", "电子", "儿童", "机械"],
        },
        {
            "platform": "amazon",
            "region": "EU",
            "rule_code": "AMZ-EU-GPSR",
            "rule_name": "GPSR 通用产品安全",
            "description": "欧盟通用产品安全法规，要求责任主体与追溯信息完整。",
            "keyword_hints": ["gpsr", "欧盟", "安全", "manufacturer", "importer"],
        },
    ]

    DEFAULT_PROFIT_FIELDS = {
        "sale_price": "price",
        "purchase_cost": "cost",
        "first_leg_logistics": "first_leg_logistics",
        "platform_commission": "commission",
        "fba_or_last_mile": "fba_or_last_mile",
        "storage_fee": "storage_fee",
        "ads_cost": "ads_cost",
        "fx_loss": "fx_loss",
        "return_loss": "return_loss",
        "ops_allocation": "ops_allocation",
    }

    def list_available_models(self) -> list[str]:
        try:
            resp = requests.get(f"{settings.ollama_base_url}/api/tags", timeout=10)
            resp.raise_for_status()
            data = resp.json()
            return [item.get("name") for item in data.get("models", []) if item.get("name")]
        except Exception:
            return [settings.ollama_default_model]

    @staticmethod
    def _ensure_model_available(model_name: str, models: list[str]) -> None:
        if models and model_name not in models:
            raise ValueError(f"Model not available: {model_name}. Available: {models}")

    def create_session(self, db: Session, *, title: str | None, scope_mode: str, selected_model: str) -> RagSession:
        models = self.list_available_models()
        self._ensure_model_available(selected_model, models)

        session_title = _safe_title(title or f"会话-{datetime.now().strftime('%m%d-%H%M')}")
        entity = RagSession(
            title=session_title,
            scope_mode=scope_mode,
            selected_model=selected_model,
            status="active",
            context_window=8,
            total_files=0,
        )
        db.add(entity)
        db.commit()
        db.refresh(entity)
        return entity

    def ensure_phase5_defaults(self, db: Session) -> None:
        exists_template = db.query(AnalysisTemplate.id).first()
        if not exists_template:
            for item in self.DEFAULT_TEMPLATES:
                db.add(
                    AnalysisTemplate(
                        name=item["name"],
                        category=item["category"],
                        prompt_prefix=item["prompt_prefix"],
                        output_schema=item.get("output_schema"),
                        enabled=1,
                    )
                )

        exists_rule = db.query(ComplianceRule.id).first()
        if not exists_rule:
            for item in self.DEFAULT_COMPLIANCE_RULES:
                db.add(
                    ComplianceRule(
                        platform=item["platform"],
                        region=item["region"],
                        rule_code=item["rule_code"],
                        rule_name=item["rule_name"],
                        description=item["description"],
                        keyword_hints=item["keyword_hints"],
                        enabled=1,
                    )
                )

        db.commit()

    @staticmethod
    def list_templates(db: Session, *, category: str | None = None) -> list[AnalysisTemplate]:
        q = db.query(AnalysisTemplate)
        if category:
            q = q.filter(AnalysisTemplate.category == category)
        return q.order_by(AnalysisTemplate.updated_at.desc()).all()

    @staticmethod
    def create_template(db: Session, payload: dict) -> AnalysisTemplate:
        entity = AnalysisTemplate(
            name=payload["name"].strip(),
            category=payload["category"],
            prompt_prefix=payload["prompt_prefix"].strip(),
            output_schema=payload.get("output_schema"),
            enabled=1 if payload.get("enabled", True) else 0,
        )
        db.add(entity)
        db.commit()
        db.refresh(entity)
        return entity

    @staticmethod
    def update_template(db: Session, entity: AnalysisTemplate, payload: dict) -> AnalysisTemplate:
        for key in ["name", "category", "prompt_prefix", "output_schema"]:
            if key in payload and payload[key] is not None:
                setattr(entity, key, payload[key])
        if "enabled" in payload and payload["enabled"] is not None:
            entity.enabled = 1 if payload["enabled"] else 0
        db.commit()
        db.refresh(entity)
        return entity

    @staticmethod
    def list_compliance_rules(
        db: Session,
        *,
        platform: str | None = None,
        region: str | None = None,
    ) -> list[ComplianceRule]:
        q = db.query(ComplianceRule)
        if platform:
            q = q.filter(ComplianceRule.platform == platform)
        if region:
            q = q.filter(ComplianceRule.region == region)
        return q.order_by(ComplianceRule.updated_at.desc()).all()

    @staticmethod
    def create_compliance_rule(db: Session, payload: dict) -> ComplianceRule:
        entity = ComplianceRule(
            platform=payload["platform"].strip().lower(),
            region=payload["region"].strip().upper(),
            rule_code=payload["rule_code"].strip(),
            rule_name=payload["rule_name"].strip(),
            description=payload["description"].strip(),
            keyword_hints=payload.get("keyword_hints") or [],
            enabled=1 if payload.get("enabled", True) else 0,
        )
        db.add(entity)
        db.commit()
        db.refresh(entity)
        return entity

    @staticmethod
    def update_compliance_rule(db: Session, entity: ComplianceRule, payload: dict) -> ComplianceRule:
        for key in ["platform", "region", "rule_code", "rule_name", "description", "keyword_hints"]:
            if key in payload and payload[key] is not None:
                val = payload[key]
                if key == "platform":
                    val = str(val).strip().lower()
                elif key == "region":
                    val = str(val).strip().upper()
                setattr(entity, key, val)
        if "enabled" in payload and payload["enabled"] is not None:
            entity.enabled = 1 if payload["enabled"] else 0
        db.commit()
        db.refresh(entity)
        return entity

    def parse_file_to_text(self, file_name: str, file_bytes: bytes) -> tuple[str, dict]:
        suffix = Path(file_name).suffix.lower()

        if suffix in {".csv", ".txt"}:
            try:
                text = file_bytes.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = file_bytes.decode("gb18030")
            return text, {"rows_estimate": max(1, text.count("\n")), "type": suffix}

        if suffix in {".xlsx", ".xls"}:
            df = pd.read_excel(BytesIO(file_bytes))
            text = df.fillna("").astype(str).to_csv(index=False)
            return text, {"rows": int(df.shape[0]), "cols": int(df.shape[1]), "type": suffix}

        if suffix == ".json":
            data = json.loads(file_bytes.decode("utf-8"))
            if isinstance(data, dict):
                text = json.dumps(data, ensure_ascii=False, indent=2)
            elif isinstance(data, list):
                text = json.dumps(data, ensure_ascii=False, indent=2)
            else:
                raise ValueError("JSON only supports object or array")
            return text, {"type": suffix}

        if suffix == ".docx":
            try:
                from docx import Document
            except Exception as exc:
                raise ValueError("docx support requires python-docx") from exc
            doc = Document(BytesIO(file_bytes))
            text = "\n".join([p.text for p in doc.paragraphs if p.text and p.text.strip()])
            return text, {"paragraphs": len(doc.paragraphs), "type": suffix}

        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except Exception as exc:
                raise ValueError("pdf support requires pypdf") from exc
            reader = PdfReader(BytesIO(file_bytes))
            pages: list[str] = []
            for page in reader.pages:
                pages.append(page.extract_text() or "")
            text = "\n".join(pages)
            extraction_mode = "native_text"
            if len(text.strip()) < 80:
                table_text = self._extract_pdf_tables(file_bytes)
                if table_text.strip():
                    text = f"{text}\n\n{table_text}".strip()
                    extraction_mode = "table_first"
            if len(text.strip()) < 80:
                text = self._ocr_pdf(file_bytes)
                extraction_mode = "layout_ocr"
            if not text.strip():
                raise ValueError("PDF 可能为扫描件，OCR未提取到有效文本")
            return text, {"pages": len(reader.pages), "type": suffix, "extraction_mode": extraction_mode}

        raise ValueError("Unsupported file type. Allowed: csv/txt/xlsx/xls/json/docx/pdf")

    @staticmethod
    def _ocr_pdf(file_bytes: bytes) -> str:
        try:
            import pypdfium2 as pdfium
            from rapidocr_onnxruntime import RapidOCR
        except Exception as exc:
            raise ValueError("扫描件PDF需要安装 rapidocr-onnxruntime 与 pypdfium2") from exc

        pdf = pdfium.PdfDocument(file_bytes)
        ocr = RapidOCR()
        all_text: list[str] = []
        try:
            for i in range(len(pdf)):
                page = pdf.get_page(i)
                try:
                    bitmap = page.render(scale=2.0)
                    img = bitmap.to_numpy()
                    result, _ = ocr(img)
                    if result:
                        line_texts = RagService._layout_order_ocr_lines(result)
                        all_text.append("\n".join(line_texts))
                finally:
                    page.close()
        finally:
            pdf.close()

        return "\n".join([x for x in all_text if x.strip()])

    @staticmethod
    def _layout_order_ocr_lines(result: list) -> list[str]:
        rows: list[tuple[float, float, str]] = []
        for item in result:
            if len(item) < 2 or not item[1]:
                continue
            box = item[0] if item and isinstance(item[0], (list, tuple)) else None
            text = str(item[1]).strip()
            if not text:
                continue
            if box and len(box) >= 4:
                xs = [float(p[0]) for p in box if isinstance(p, (list, tuple)) and len(p) >= 2]
                ys = [float(p[1]) for p in box if isinstance(p, (list, tuple)) and len(p) >= 2]
                if xs and ys:
                    rows.append((sum(ys) / len(ys), min(xs), text))
                    continue
            rows.append((0.0, float(len(rows)), text))

        rows.sort(key=lambda x: (round(x[0] / 12.0), x[1]))
        return [x[2] for x in rows]

    @staticmethod
    def _extract_pdf_tables(file_bytes: bytes) -> str:
        try:
            import pdfplumber
        except Exception:
            return ""

        lines: list[str] = []
        try:
            with pdfplumber.open(BytesIO(file_bytes)) as pdf:
                for page_idx, page in enumerate(pdf.pages, start=1):
                    tables = page.extract_tables() or []
                    for t_idx, table in enumerate(tables, start=1):
                        if not table:
                            continue
                        lines.append(f"[Table p{page_idx}-{t_idx}]")
                        for row in table:
                            cells = [(cell or "").replace("\n", " ").strip() for cell in row]
                            if any(cells):
                                lines.append(" | ".join(cells))
        except Exception:
            return ""

        return "\n".join(lines)

    @staticmethod
    def split_chunks(text: str, chunk_size: int = 900, overlap: int = 120) -> list[str]:
        norm = re.sub(r"\s+", " ", text).strip()
        if not norm:
            return []

        chunks: list[str] = []
        start = 0
        n = len(norm)
        while start < n:
            end = min(start + chunk_size, n)
            chunks.append(norm[start:end])
            if end >= n:
                break
            start = max(end - overlap, start + 1)
        return chunks

    @staticmethod
    def _embedding_hash(text: str) -> str:
        return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()

    def embed_text(self, db: Session, text: str) -> list[float]:
        key = self._embedding_hash(text)
        cached = (
            db.query(RagEmbeddingCache)
            .filter(RagEmbeddingCache.text_hash == key, RagEmbeddingCache.model_name == settings.ollama_embedding_model)
            .first()
        )
        if cached and cached.embedding:
            return [float(x) for x in cached.embedding]

        resp = requests.post(
            f"{settings.ollama_base_url}/api/embeddings",
            json={"model": settings.ollama_embedding_model, "prompt": text},
            timeout=min(settings.ai_task_timeout_seconds, 120),
        )
        resp.raise_for_status()
        data = resp.json()
        emb = data.get("embedding")
        if not isinstance(emb, list):
            raise ValueError("embedding response invalid")
        values = [float(x) for x in emb]
        with db.begin_nested():
            db.add(RagEmbeddingCache(model_name=settings.ollama_embedding_model, text_hash=key, embedding=values))
            try:
                db.flush()
            except IntegrityError:
                pass
        return values

    def ingest_file(self, db: Session, *, session: RagSession, file_name: str, file_bytes: bytes) -> RagFile:
        text, meta = self.parse_file_to_text(file_name, file_bytes)
        if not text.strip():
            raise ValueError("文件解析后为空，请检查文件内容")

        chunks = self.split_chunks(text, chunk_size=settings.rag_chunk_size, overlap=settings.rag_chunk_overlap)
        if not chunks:
            raise ValueError("文件无法切分为有效文本块")

        file_entity = RagFile(
            session_id=session.id,
            filename=file_name,
            file_type=Path(file_name).suffix.lower(),
            file_size=len(file_bytes),
            status="processing",
            content_text=text,
            metadata_json=meta,
        )
        db.add(file_entity)
        db.flush()

        for idx, chunk in enumerate(chunks, start=1):
            emb = self.embed_text(db, chunk)
            db.add(
                RagChunk(
                    session_id=session.id,
                    file_id=file_entity.id,
                    chunk_index=idx,
                    content=chunk,
                    embedding=emb,
                )
            )

        file_entity.status = "ready"
        session.total_files += 1
        session.last_active_at = _now()

        if session.title.startswith("会话-") and session.total_files == 1:
            stem = Path(file_name).stem.strip()
            session.title = _safe_title(f"{stem} 问答分析")

        db.commit()
        db.refresh(file_entity)
        return file_entity

    def _build_hybrid_context(self, db: Session) -> str:
        products = db.query(Product).filter(Product.deleted_at.is_(None)).order_by(Product.id.desc()).limit(8).all()
        if not products:
            return ""
        lines = ["系统商品数据摘要:"]
        for item in products:
            lines.append(
                f"SKU={item.sku_code}, 标题={item.title_zh}, 价格={item.currency} {item.price}, 库存={item.stock}, 状态={item.status}"
            )
        return "\n".join(lines)

    def answer_question(
        self,
        db: Session,
        *,
        session: RagSession,
        question: str,
        analysis_mode: str = "general",
        template_id: int | None = None,
        file_ids: list[int] | None = None,
        file_types: list[str] | None = None,
        quote_message_ids: list[int] | None = None,
        progress_cb: Callable[[int, str], None] | None = None,
    ) -> tuple[str, list[dict], int, dict | None]:
        if session.status == "stopped":
            raise ValueError("会话已停止，请重试或新建会话")

        if progress_cb:
            progress_cb(10, "开始向量化问题")
        started = datetime.now()
        q_emb = self.embed_text(db, question)
        if progress_cb:
            progress_cb(25, "开始检索知识片段")

        file_ids = file_ids or []
        wanted_types = {x.strip().lower() for x in (file_types or []) if x and x.strip()}

        file_query = db.query(RagFile.id, RagFile.filename, RagFile.file_type).filter(RagFile.session_id == session.id)
        if file_ids:
            file_query = file_query.filter(RagFile.id.in_(file_ids))
        if wanted_types:
            file_query = file_query.filter(RagFile.file_type.in_(wanted_types))
        file_rows = file_query.all()
        selected_file_ids = [row.id for row in file_rows]
        if not selected_file_ids:
            raise ValueError("当前筛选条件下没有可检索文件")

        chunks = db.query(RagChunk).filter(RagChunk.session_id == session.id, RagChunk.file_id.in_(selected_file_ids)).all()
        if not chunks:
            raise ValueError("该会话尚未上传可检索文件")

        coarse: list[tuple[float, RagChunk]] = []
        for chunk in chunks:
            lexical = _lexical_overlap_score(question, chunk.content)
            coarse.append((lexical, chunk))

        coarse.sort(key=lambda x: x[0], reverse=True)
        coarse_limit = max(settings.rag_top_k * 8, 40)
        candidates = [item[1] for item in coarse[:coarse_limit]]
        if not candidates:
            candidates = chunks[:coarse_limit]

        scored: list[tuple[float, RagChunk]] = []
        for chunk in candidates:
            if not chunk.embedding:
                continue
            semantic = _cosine_similarity(q_emb, chunk.embedding)
            lexical = _lexical_overlap_score(question, chunk.content)
            hybrid_score = semantic * 0.85 + lexical * 0.15
            scored.append((hybrid_score, chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[: settings.rag_top_k]

        citations: list[dict] = []
        context_blocks: list[str] = []
        file_name_map = {item.id: item.filename for item in file_rows}

        for score, chunk in top:
            excerpt = chunk.content[:320]
            context_blocks.append(
                f"[文件:{file_name_map.get(chunk.file_id, 'unknown')} | 片段:{chunk.chunk_index} | 相关度:{score:.4f}]\n{chunk.content}"
            )
            citations.append(
                {
                    "file_id": chunk.file_id,
                    "file_name": file_name_map.get(chunk.file_id, "unknown"),
                    "chunk_index": chunk.chunk_index,
                    "score": round(float(score), 6),
                    "excerpt": excerpt,
                }
            )

        if progress_cb:
            progress_cb(45, "组织上下文并构建提示词")

        hybrid_context = self._build_hybrid_context(db) if session.scope_mode == "hybrid" else ""
        rag_context = "\n\n".join(context_blocks)
        history_blocks: list[str] = []
        if session.context_window > 0:
            recent_messages = (
                db.query(RagMessage)
                .filter(RagMessage.session_id == session.id)
                .order_by(RagMessage.id.desc())
                .limit(session.context_window)
                .all()
            )
            for msg in reversed(recent_messages):
                role = "用户" if msg.role == "user" else "助手"
                history_blocks.append(f"[{role}] {msg.content}")

        quote_blocks: list[str] = []
        q_ids = [int(x) for x in (quote_message_ids or []) if int(x) > 0]
        if q_ids:
            quoted = (
                db.query(RagMessage)
                .filter(RagMessage.session_id == session.id, RagMessage.id.in_(q_ids))
                .order_by(RagMessage.id.asc())
                .all()
            )
            for msg in quoted:
                role = "用户" if msg.role == "user" else "助手"
                quote_blocks.append(f"[引用#{msg.id}-{role}] {msg.content}")

        template_prompt = ""
        template_schema: dict[str, Any] | None = None
        if template_id:
            tpl = db.query(AnalysisTemplate).filter(AnalysisTemplate.id == template_id, AnalysisTemplate.enabled == 1).first()
            if tpl:
                template_prompt = tpl.prompt_prefix.strip()
                template_schema = tpl.output_schema

        if analysis_mode == "profit":
            profit_answer, trace_payload = self._build_profit_answer(db=db, session=session)
            if profit_answer:
                elapsed_ms = int((datetime.now() - started).total_seconds() * 1000)
                db.add(RagMessage(session_id=session.id, role="user", content=question, model_name=session.selected_model))
                db.add(
                    RagMessage(
                        session_id=session.id,
                        role="assistant",
                        content=profit_answer,
                        citations=citations,
                        trace_payload=trace_payload,
                        model_name=session.selected_model,
                        duration_ms=elapsed_ms,
                    )
                )
                session.last_active_at = _now()
                if session.title.startswith("会话-"):
                    session.title = _safe_title(question)
                db.commit()
                return profit_answer, citations, elapsed_ms, trace_payload

        compliance_trace = None
        if analysis_mode == "compliance":
            compliance_trace = self._scan_compliance_risks(db=db, context_text=rag_context)

        mode_prompt = self._analysis_mode_prompt(analysis_mode)
        prompt = (
            "你是跨境电商数据分析助手。\n"
            "请严格基于给定资料回答，若资料不足请明确说明‘资料不足’并指出还需要什么数据。\n"
            "回答结构建议: 结论 -> 关键依据 -> 可执行建议。\n"
            "如果涉及利润，请展示可追溯过程和公式。\n\n"
            f"【模板指导】\n{template_prompt or '无'}\n\n"
            "【结构化输出要求】\n"
            "若提供结构模板，请在答案末尾补充一个 JSON 对象（仅对象，不要数组），字段尽量与模板一致。\n"
            f"结构模板:\n{self._schema_prompt(template_schema)}\n\n"
            f"【分析模式】\n{mode_prompt}\n\n"
            f"【用户问题】\n{question}\n\n"
            f"【近期会话上下文】\n{'\\n'.join(history_blocks) if history_blocks else '无'}\n\n"
            f"【显式引用消息】\n{'\\n'.join(quote_blocks) if quote_blocks else '无'}\n\n"
            f"【知识库检索片段】\n{rag_context}\n\n"
            f"【系统业务上下文】\n{hybrid_context}\n"
        )

        if progress_cb:
            progress_cb(70, "调用模型生成答案")
        try:
            resp = requests.post(
                f"{settings.ollama_base_url}/api/generate",
                json={"model": session.selected_model, "prompt": prompt, "stream": False},
                timeout=settings.ai_task_timeout_seconds,
            )
            resp.raise_for_status()
        except requests.Timeout as exc:
            raise TimeoutError("模型处理超过5分钟，请重试或停止会话") from exc

        answer = resp.json().get("response", "").strip()
        if not answer:
            answer = "模型未返回有效内容，请重试。"
        structured_output = self._extract_structured_output(answer, template_schema)

        trace_payload = compliance_trace

        elapsed_ms = int((datetime.now() - started).total_seconds() * 1000)

        db.add(RagMessage(session_id=session.id, role="user", content=question, model_name=session.selected_model))
        db.add(
            RagMessage(
                session_id=session.id,
                role="assistant",
                content=answer,
                citations=citations,
                trace_payload=trace_payload,
                structured_output=structured_output,
                model_name=session.selected_model,
                duration_ms=elapsed_ms,
            )
        )
        session.last_active_at = _now()
        if session.title.startswith("会话-"):
            session.title = _safe_title(question)
        db.commit()

        if progress_cb:
            progress_cb(100, "任务完成")

        merged_trace = dict(trace_payload or {}) if trace_payload else {}
        if structured_output is not None:
            merged_trace["structured_output"] = structured_output

        return answer, citations, elapsed_ms, (merged_trace if merged_trace else None)

    def branch_session(
        self,
        db: Session,
        *,
        session: RagSession,
        source_message_id: int,
        title: str | None,
    ) -> RagSession:
        source_msg = (
            db.query(RagMessage)
            .filter(RagMessage.session_id == session.id, RagMessage.id == source_message_id)
            .first()
        )
        if not source_msg:
            raise ValueError("Source message not found in current session")

        new_session = RagSession(
            title=_safe_title(title or f"{session.title}-分支"),
            scope_mode=session.scope_mode,
            selected_model=session.selected_model,
            status="active",
            parent_session_id=session.id,
            context_window=session.context_window,
            total_files=0,
            profit_config_json=session.profit_config_json,
            profit_config_source=session.profit_config_source,
        )
        db.add(new_session)
        db.flush()

        src_files = db.query(RagFile).filter(RagFile.session_id == session.id).all()
        file_id_map: dict[int, int] = {}
        for f in src_files:
            cloned_file = RagFile(
                session_id=new_session.id,
                filename=f.filename,
                file_type=f.file_type,
                file_size=f.file_size,
                status=f.status,
                content_text=f.content_text,
                metadata_json=f.metadata_json,
            )
            db.add(cloned_file)
            db.flush()
            file_id_map[f.id] = cloned_file.id

        src_chunks = db.query(RagChunk).filter(RagChunk.session_id == session.id).all()
        for c in src_chunks:
            mapped_file_id = file_id_map.get(c.file_id)
            if not mapped_file_id:
                continue
            db.add(
                RagChunk(
                    session_id=new_session.id,
                    file_id=mapped_file_id,
                    chunk_index=c.chunk_index,
                    content=c.content,
                    embedding=c.embedding,
                )
            )

        src_messages = (
            db.query(RagMessage)
            .filter(RagMessage.session_id == session.id, RagMessage.id <= source_message_id)
            .order_by(RagMessage.id.asc())
            .all()
        )
        for m in src_messages:
            db.add(
                RagMessage(
                    session_id=new_session.id,
                    role=m.role,
                    content=m.content,
                    citations=m.citations,
                    trace_payload=m.trace_payload,
                    structured_output=m.structured_output,
                    model_name=m.model_name,
                    duration_ms=m.duration_ms,
                )
            )

        new_session.total_files = len(src_files)
        new_session.last_active_at = _now()
        db.commit()
        db.refresh(new_session)
        return new_session

    @staticmethod
    def _analysis_mode_prompt(mode: str) -> str:
        mapping = {
            "general": "通用问答模式",
            "product_insight": "聚焦选品与竞品洞察，优先输出市场机会点、竞品差异、风险",
            "sales_ads": "聚焦销售与广告数据，优先输出CTR/CPC/ACoS/ROI相关建议",
            "profit": "聚焦利润核算与成本结构，优先输出可执行的利润提升建议",
            "compliance": "聚焦合规与风险，优先输出认证、侵权、平台规则风险提示",
        }
        return mapping.get(mode, mapping["general"])

    @staticmethod
    def _schema_prompt(schema: dict[str, Any] | None) -> str:
        if not schema:
            return "无"
        return json.dumps(schema, ensure_ascii=False, indent=2)

    @staticmethod
    def _extract_structured_output(answer: str, schema: dict[str, Any] | None) -> dict | None:
        if not schema:
            return None
        candidates = re.findall(r"\{[\s\S]*?\}", answer)
        for item in reversed(candidates):
            try:
                data = json.loads(item)
                if isinstance(data, dict):
                    return data
            except Exception:
                continue
        return None

    @staticmethod
    def _scan_compliance_risks(db: Session, *, context_text: str) -> dict:
        rules = db.query(ComplianceRule).filter(ComplianceRule.enabled == 1).all()
        low_ctx = context_text.lower()
        hits: list[dict] = []
        for rule in rules:
            hints = rule.keyword_hints or []
            matched = [kw for kw in hints if str(kw).strip() and str(kw).lower() in low_ctx]
            if matched:
                hits.append(
                    {
                        "platform": rule.platform,
                        "region": rule.region,
                        "rule_code": rule.rule_code,
                        "rule_name": rule.rule_name,
                        "description": rule.description,
                        "matched_keywords": matched,
                        "risk_level": "high" if len(matched) >= 2 else "medium",
                    }
                )
        return {
            "compliance_rule_hits": hits,
            "hit_count": len(hits),
            "scan_scope": "amazon_us_eu",
        }

    def create_async_ask_task(
        self,
        db: Session,
        *,
        session: RagSession,
        question: str,
        analysis_mode: str,
        template_id: int | None,
        file_ids: list[int],
        file_types: list[str],
        quote_message_ids: list[int],
    ) -> RagAskTask:
        task = RagAskTask(
            session_id=session.id,
            question=question,
            analysis_mode=analysis_mode,
            status="running",
            progress=0,
            stage_logs=[{"time": _now().isoformat(), "stage": "queued", "message": "任务已创建"}],
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        def _runner() -> None:
            from app.db.session import SessionLocal

            run_db = SessionLocal()
            try:
                run_task = run_db.query(RagAskTask).filter(RagAskTask.id == task.id).first()
                run_session = run_db.query(RagSession).filter(RagSession.id == session.id).first()
                if not run_task or not run_session:
                    return

                def progress_cb(percent: int, message: str) -> None:
                    latest = run_db.query(RagAskTask).filter(RagAskTask.id == task.id).first()
                    if not latest or latest.status != "running":
                        raise RuntimeError("task-stopped")
                    logs = list(latest.stage_logs or [])
                    logs.append(
                        {
                            "time": _now().isoformat(),
                            "stage": "running",
                            "progress": int(max(0, min(percent, 100))),
                            "message": message,
                        }
                    )
                    latest.progress = int(max(0, min(percent, 100)))
                    latest.stage_logs = logs
                    run_db.commit()

                try:
                    answer, citations, elapsed_ms, trace_payload = self.answer_question(
                        run_db,
                        session=run_session,
                        question=question,
                        analysis_mode=analysis_mode,
                        template_id=template_id,
                        file_ids=file_ids,
                        file_types=file_types,
                        quote_message_ids=quote_message_ids,
                        progress_cb=progress_cb,
                    )
                    run_task.status = "success"
                    run_task.progress = 100
                    run_task.answer = answer
                    run_task.citations = citations
                    run_task.trace_payload = trace_payload
                    run_task.elapsed_ms = elapsed_ms
                    logs = list(run_task.stage_logs or [])
                    logs.append({"time": _now().isoformat(), "stage": "done", "progress": 100, "message": "问答完成"})
                    run_task.stage_logs = logs
                    run_db.commit()
                except RuntimeError as exc:
                    if str(exc) == "task-stopped":
                        run_task.status = "stopped"
                        logs = list(run_task.stage_logs or [])
                        logs.append({"time": _now().isoformat(), "stage": "stopped", "message": "用户已停止任务"})
                        run_task.stage_logs = logs
                        run_db.commit()
                    else:
                        raise
                except Exception as exc:
                    run_task.status = "failed"
                    run_task.error_message = str(exc)
                    logs = list(run_task.stage_logs or [])
                    logs.append({"time": _now().isoformat(), "stage": "failed", "message": str(exc)})
                    run_task.stage_logs = logs
                    run_db.commit()
            finally:
                run_db.close()

        threading.Thread(target=_runner, daemon=True).start()
        return task

    @staticmethod
    def stop_async_ask_task(db: Session, task: RagAskTask) -> RagAskTask:
        if task.status == "running":
            task.status = "stopped"
            logs = list(task.stage_logs or [])
            logs.append({"time": _now().isoformat(), "stage": "stopped", "message": "已请求停止"})
            task.stage_logs = logs
            db.commit()
            db.refresh(task)
        return task

    def get_profit_config(self, session: RagSession) -> dict:
        base_terms = {
            "first_leg_logistics": 0.0,
            "platform_commission": 0.0,
            "fba_or_last_mile": 0.0,
            "storage_fee": 0.0,
            "ads_cost": 0.0,
            "fx_loss": 0.0,
            "return_loss": 0.0,
            "ops_allocation": 0.0,
        }
        if session.profit_config_json:
            cfg = dict(session.profit_config_json)
            cfg.setdefault("field_mapping", dict(self.DEFAULT_PROFIT_FIELDS))
            cfg.setdefault("terms", base_terms)
            return cfg
        return {"field_mapping": dict(self.DEFAULT_PROFIT_FIELDS), "terms": base_terms}

    def set_profit_config(self, db: Session, *, session: RagSession, config: dict, source: str) -> dict:
        cfg = {
            "field_mapping": config.get("field_mapping", {}),
            "terms": config.get("terms", {}),
        }
        session.profit_config_json = cfg
        session.profit_config_source = source
        session.last_active_at = _now()
        db.commit()
        return cfg

    def load_profit_config_from_file(self, file_name: str, file_bytes: bytes) -> dict:
        suffix = Path(file_name).suffix.lower()
        if suffix == ".json":
            data = json.loads(file_bytes.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON 配置必须是对象")
            return data
        if suffix in {".csv", ".txt"}:
            text = file_bytes.decode("utf-8-sig")
            reader = csv.DictReader(StringIO(text))
            field_mapping: dict[str, str] = {}
            terms: dict[str, float] = {}
            for row in reader:
                target = (row.get("target") or "").strip()
                source = (row.get("source") or "").strip()
                term_val = (row.get("term") or "").strip()
                if target and source:
                    field_mapping[target] = source
                if target and term_val:
                    try:
                        terms[target] = float(term_val)
                    except ValueError:
                        continue
            return {"field_mapping": field_mapping, "terms": terms}
        raise ValueError("利润配置文件仅支持 json/csv/txt")

    def _build_profit_answer(self, db: Session, session: RagSession) -> tuple[str | None, dict | None]:
        file_row = (
            db.query(RagFile)
            .filter(RagFile.session_id == session.id, RagFile.status == "ready")
            .order_by(RagFile.id.desc())
            .first()
        )
        if not file_row:
            return None, None

        try:
            df = pd.read_csv(StringIO(file_row.content_text))
        except Exception:
            return None, None

        if df.empty:
            return None, None

        cfg = self.get_profit_config(session)
        mapping = cfg.get("field_mapping", {})
        terms = cfg.get("terms", {})
        norm_cols = {str(col).strip().lower(): col for col in df.columns}

        def get_series(target: str, default: float = 0.0):
            src = mapping.get(target, "")
            col = norm_cols.get(str(src).strip().lower())
            if col is None:
                return pd.Series([default] * len(df))
            return pd.to_numeric(df[col], errors="coerce").fillna(default)

        sale = get_series("sale_price")
        purchase = get_series("purchase_cost")
        first_leg = get_series("first_leg_logistics", float(terms.get("first_leg_logistics", 0.0)))
        commission = get_series("platform_commission", float(terms.get("platform_commission", 0.0)))
        fba = get_series("fba_or_last_mile", float(terms.get("fba_or_last_mile", 0.0)))
        storage = get_series("storage_fee", float(terms.get("storage_fee", 0.0)))
        ads = get_series("ads_cost", float(terms.get("ads_cost", 0.0)))
        fx = get_series("fx_loss", float(terms.get("fx_loss", 0.0)))
        ret = get_series("return_loss", float(terms.get("return_loss", 0.0)))
        ops = get_series("ops_allocation", float(terms.get("ops_allocation", 0.0)))

        net_profit = sale - purchase - first_leg - commission - fba - storage - ads - fx - ret - ops
        cost_total = purchase + first_leg + commission + fba + storage + ads + fx + ret + ops
        roi = net_profit / cost_total.replace(0, pd.NA)

        top_n = min(5, len(df))
        result_rows = []
        for idx in range(top_n):
            result_rows.append(
                {
                    "row": int(idx + 1),
                    "sale_price": float(sale.iloc[idx]),
                    "net_profit": float(net_profit.iloc[idx]),
                    "roi": float(roi.iloc[idx]) if pd.notna(roi.iloc[idx]) else None,
                }
            )

        avg_profit = float(net_profit.mean())
        avg_roi = float(roi.dropna().mean()) if not roi.dropna().empty else None
        answer = (
            f"已完成利润分析：样本 {len(df)} 行，平均净利润 {avg_profit:.2f}。"
            + (f" 平均ROI {avg_roi:.2f}。" if avg_roi is not None else "")
            + " 可点击“查看计算过程”查看字段映射、公式与样本明细。"
        )

        trace = {
            "formula": "净利润 = 售价 - 采购成本 - 头程物流 - 平台佣金 - FBA/尾程配送 - 仓储费 - 广告费 - 提现/汇损 - 退换货损耗 - 运营分摊",
            "field_mapping": mapping,
            "default_terms": terms,
            "rows_preview": result_rows,
            "summary": {
                "rows": int(len(df)),
                "avg_net_profit": avg_profit,
                "avg_roi": avg_roi,
            },
        }
        return answer, trace

    @staticmethod
    def export_report(db: Session, session: RagSession, export_format: str) -> str:
        last_answer = (
            db.query(RagMessage)
            .filter(RagMessage.session_id == session.id, RagMessage.role == "assistant")
            .order_by(RagMessage.id.desc())
            .first()
        )
        if not last_answer:
            raise ValueError("暂无可导出的分析结果")

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if export_format == "excel":
            file_name = f"rag_report_{session.id}_{stamp}.xlsx"
            object_key = f"rag_exports/{file_name}"
            data = {
                "session_id": [session.id],
                "session_title": [session.title],
                "model": [session.selected_model],
                "answer": [last_answer.content],
                "generated_at": [datetime.now().isoformat()],
            }
            stream = BytesIO()
            pd.DataFrame(data).to_excel(stream, index=False)
            return object_storage.save_bytes(
                object_key=object_key,
                content=stream.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        elif export_format == "word":
            try:
                from docx import Document
            except Exception as exc:
                raise ValueError("word 导出需要 python-docx") from exc
            file_name = f"rag_report_{session.id}_{stamp}.docx"
            object_key = f"rag_exports/{file_name}"
            doc = Document()
            doc.add_heading("跨境电商分析报告", level=1)
            doc.add_paragraph(f"会话: {session.title}")
            doc.add_paragraph(f"模型: {session.selected_model}")
            doc.add_paragraph(f"生成时间: {datetime.now().isoformat()}")
            doc.add_heading("分析结论", level=2)
            doc.add_paragraph(last_answer.content)
            if last_answer.citations:
                doc.add_heading("参考依据", level=2)
                for idx, item in enumerate(last_answer.citations, start=1):
                    doc.add_paragraph(
                        f"{idx}. 文件={item.get('file_name')} 片段={item.get('chunk_index')} 相关度={item.get('score')}"
                    )
            stream = BytesIO()
            doc.save(stream)
            return object_storage.save_bytes(
                object_key=object_key,
                content=stream.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        else:
            raise ValueError("仅支持 excel 或 word")


rag_service = RagService()
