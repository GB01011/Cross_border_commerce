from __future__ import annotations

import json
import math
import re
import csv
from datetime import datetime, timezone
from io import BytesIO, StringIO
from pathlib import Path

import pandas as pd
import requests
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.product import Product
from app.models.rag_workspace import RagChunk, RagFile, RagMessage, RagSession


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


class RagService:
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
            total_files=0,
        )
        db.add(entity)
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
            if not text.strip():
                text = self._ocr_pdf(file_bytes)
            if not text.strip():
                raise ValueError("PDF 可能为扫描件，OCR未提取到有效文本")
            return text, {"pages": len(reader.pages), "type": suffix}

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
                        line_texts = [item[1] for item in result if len(item) > 1 and item[1]]
                        all_text.append("\n".join(line_texts))
                finally:
                    page.close()
        finally:
            pdf.close()

        return "\n".join([x for x in all_text if x.strip()])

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

    def embed_text(self, text: str) -> list[float]:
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
        return [float(x) for x in emb]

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
            emb = self.embed_text(chunk)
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
    ) -> tuple[str, list[dict], int, dict | None]:
        if session.status == "stopped":
            raise ValueError("会话已停止，请重试或新建会话")

        started = datetime.now()
        q_emb = self.embed_text(question)
        chunks = db.query(RagChunk).filter(RagChunk.session_id == session.id).all()
        if not chunks:
            raise ValueError("该会话尚未上传可检索文件")

        scored: list[tuple[float, RagChunk]] = []
        for chunk in chunks:
            if not chunk.embedding:
                continue
            scored.append((_cosine_similarity(q_emb, chunk.embedding), chunk))

        scored.sort(key=lambda x: x[0], reverse=True)
        top = scored[: settings.rag_top_k]

        citations: list[dict] = []
        context_blocks: list[str] = []
        file_name_map = {
            item.id: item.filename
            for item in db.query(RagFile.id, RagFile.filename).filter(RagFile.session_id == session.id).all()
        }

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

        hybrid_context = self._build_hybrid_context(db) if session.scope_mode == "hybrid" else ""
        rag_context = "\n\n".join(context_blocks)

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

        mode_prompt = self._analysis_mode_prompt(analysis_mode)
        prompt = (
            "你是跨境电商数据分析助手。\n"
            "请严格基于给定资料回答，若资料不足请明确说明‘资料不足’并指出还需要什么数据。\n"
            "回答结构建议: 结论 -> 关键依据 -> 可执行建议。\n"
            "如果涉及利润，请展示可追溯过程和公式。\n\n"
            f"【分析模式】\n{mode_prompt}\n\n"
            f"【用户问题】\n{question}\n\n"
            f"【知识库检索片段】\n{rag_context}\n\n"
            f"【系统业务上下文】\n{hybrid_context}\n"
        )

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

        elapsed_ms = int((datetime.now() - started).total_seconds() * 1000)

        db.add(RagMessage(session_id=session.id, role="user", content=question, model_name=session.selected_model))
        db.add(
            RagMessage(
                session_id=session.id,
                role="assistant",
                content=answer,
                citations=citations,
                trace_payload=None,
                model_name=session.selected_model,
                duration_ms=elapsed_ms,
            )
        )
        session.last_active_at = _now()
        if session.title.startswith("会话-"):
            session.title = _safe_title(question)
        db.commit()

        return answer, citations, elapsed_ms, None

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

        base_path = Path(settings.media_root).resolve()
        target_dir = base_path / "rag_exports"
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        if export_format == "excel":
            target = target_dir / f"rag_report_{session.id}_{stamp}.xlsx"
            data = {
                "session_id": [session.id],
                "session_title": [session.title],
                "model": [session.selected_model],
                "answer": [last_answer.content],
                "generated_at": [datetime.now().isoformat()],
            }
            pd.DataFrame(data).to_excel(target, index=False)
        elif export_format == "word":
            try:
                from docx import Document
            except Exception as exc:
                raise ValueError("word 导出需要 python-docx") from exc
            target = target_dir / f"rag_report_{session.id}_{stamp}.docx"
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
            doc.save(target)
        else:
            raise ValueError("仅支持 excel 或 word")

        relative = target.relative_to(base_path).as_posix()
        return f"{settings.media_base_url.rstrip('/')}/{relative}"


rag_service = RagService()
